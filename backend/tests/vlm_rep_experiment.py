"""Blind, manual VLM rep-count evaluation using consented private fixtures."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from typing import Annotated, Literal

import cv2
import httpx
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.compress import FfmpegCompressor
from app.config import load_dotenv
from app.lifts import Lift
from app.llm.client import KeyFrame, LLMMessage, LLMRequest, make_llm_client
from app.llm.prompt import encode_jpeg
from app.llm.providers import PROVIDERS
from app.pricing import DEFAULT_PRICES_PATH, load_price_table
from app.video import OpenCVMediaPipeBackend
from tests.real_video_regression import FIXTURES, load_cases, ratio, verify_original

SAMPLE_INTERVAL = 0.25
MAX_LONG_EDGE = 640
EXPERIMENT_OUTPUT_TOKENS = 6144
FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)
Evidence = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Interval(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    start: Seconds
    end: Seconds


class Repetition(Interval):
    turn: Seconds
    visible_reference: Literal["body", "equipment"]
    start_evidence: Evidence
    turn_evidence: Evidence
    end_evidence: Evidence


class ExcludedMovement(Interval):
    kind: Literal["incomplete_rep", "unrelated", "ambiguous"]
    evidence: Evidence


class CountReply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    exercise: Lift | None
    variation: Evidence | None
    sufficient_evidence: bool
    rep_count: int | None = Field(ge=1)
    repetitions: list[Repetition]
    excluded_movements: list[ExcludedMovement]
    withhold_reason: Evidence | None


PROMPT = """Identify a single exercise and any complete repetitions you can see in the chronological images.
The seconds stamped above the images are video times. Use those exact times for each rep's start,
turn (the opposite phase), and end. The start and end must show a return to the appropriate position
for that exercise. Give short, observable evidence separately for each of the three phases. If using
equipment, describe the same visible part moving through the whole cycle. Separate setup, walking,
racking, incomplete reps and ambiguous motions. Include excluded movements when they matter to the count.
Do not extrapolate through occlusions, count unrelated movements, or give form feedback.
Only give a count when every claimed cycle and the completeness of the set are supported. If evidence is
insufficient, use null for rep_count, an empty repetitions list, and a specific withhold_reason. Use null
for exercise if unknown, unsupported or ambiguous. Return one JSON object matching this schema:
"""


def sample_frames(decoded):
    """Keep frames across the whole clip and stamp their original presentation times."""
    samples = []
    next_time = 0.0

    def stamp(index, image, timestamp):
        height, width = image.shape[:2]
        edge = max(height, width)
        if edge > MAX_LONG_EDGE:
            image = cv2.resize(image, (round(width * MAX_LONG_EDGE / edge), round(height * MAX_LONG_EDGE / edge)),
                               interpolation=cv2.INTER_AREA)
        tagged = cv2.copyMakeBorder(image, 28, 0, 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        cv2.putText(tagged, f"{timestamp:.3f}s", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, .52, (255, 255, 255), 1, cv2.LINE_AA)
        samples.append(KeyFrame(index, round(timestamp, 3), None, encode_jpeg(tagged)))

    last = None
    for index, image, timestamp in decoded:
        if not math.isfinite(timestamp) or timestamp < 0 or last and timestamp < last[2]:
            raise ValueError("invalid video presentation timestamps")
        last = (index, image, timestamp)
        if timestamp + 1e-6 >= next_time:
            stamp(*last)
            next_time = (math.floor((timestamp + 1e-6) / SAMPLE_INTERVAL) + 1) * SAMPLE_INTERVAL
    if not samples or last[2] <= 0:
        raise ValueError("no video timeline to sample")
    if last[2] - samples[-1].timestamp >= SAMPLE_INTERVAL / 2:
        stamp(*last)
    return samples


def validate_count(text, frames):
    """Validate a blind response against what was sent. Visual truth is scored separately."""
    match = FENCE.fullmatch(text)
    try:
        reply = CountReply.model_validate_json(match[1] if match else text)
    except ValidationError:
        return None, "invalid_schema"
    record = reply.model_dump()
    if not reply.sufficient_evidence:
        if reply.rep_count is not None or reply.repetitions or not reply.withhold_reason:
            return record, "contradictory_reply"
        return record, "insufficient_evidence"
    if reply.withhold_reason or not reply.exercise:
        return record, "contradictory_reply"
    if reply.rep_count is None or reply.rep_count != len(reply.repetitions):
        return record, "count_interval_mismatch"

    supplied = {frame.timestamp for frame in frames}
    previous_end = -1
    for rep in reply.repetitions:
        if not rep.start < rep.turn < rep.end or not {rep.start, rep.turn, rep.end} <= supplied:
            return record, "invalid_timestamps"
        if previous_end > rep.start:
            return record, "overlapping_repetitions"
        if rep.turn_evidence.casefold() in (rep.start_evidence.casefold(), rep.end_evidence.casefold()):
            return record, "missing_phase_evidence"
        previous_end = rep.end
    for excluded in reply.excluded_movements:
        if not excluded.start < excluded.end or not {excluded.start, excluded.end} <= supplied:
            return record, "invalid_timestamps"
        if excluded.kind == "ambiguous":
            return record, "ambiguous_movement"
        if any(excluded.start < rep.end and rep.start < excluded.end for rep in reply.repetitions):
            return record, "contradictory_reply"
    return record, None


def claude_count_schema(schema):
    """Remove transport-unsupported constraints that the local validator still enforces."""
    if isinstance(schema, dict):
        return {key: claude_count_schema(value) for key, value in schema.items()
                if key not in {"minimum", "minLength", "maxLength"}}
    if isinstance(schema, list):
        return [claude_count_schema(value) for value in schema]
    return schema


def assess_clip(provider, frames, prices, *, structured=False):
    timestamps = ", ".join(f"{frame.timestamp:.3f}" for frame in frames)
    message = f"Review the supplied frames in order. Image timestamps (seconds): {timestamps}"
    schema = CountReply.model_json_schema()
    prompt = PROMPT + json.dumps(schema)
    if structured:
        prompt += ("\nUse a supplied image timestamp for every interval endpoint, including excluded movements. "
                   "Keep each variation, evidence sentence, and withholding reason at most 200 characters.")
    request = LLMRequest(prompt, [LLMMessage("user", message)], frames, max_output_tokens=EXPERIMENT_OUTPUT_TOKENS,
                         response_schema=claude_count_schema(schema) if structured else None)
    start = perf_counter()
    try:
        reply = provider.complete(request)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
        status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
        return {"estimate": None, "reason": "provider_error", "response": None, "http_status": status,
                "cost_usd": None, "api_seconds": perf_counter() - start}
    elapsed = perf_counter() - start
    response, reason = validate_count(reply.text, frames)
    return {"estimate": response if not reason else None, "reason": reason, "response": response,
            "invalid_reply": reply.text if reason == "invalid_schema" else None,
            "api_seconds": elapsed, "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens,
            "provider": reply.provider, "model": reply.model,
            "cost_usd": prices.cost(reply.model, reply.input_tokens, reply.output_tokens)}


def combined_result(pose_count, selected, estimate):
    """Counterfactual comparison. This experiment never publishes a production estimate."""
    if pose_count is not None:
        return pose_count, "pose"
    if estimate is None:
        return None, "withheld"
    if selected != estimate["exercise"]:
        return None, "exercise_mismatch"
    return estimate["rep_count"], "vlm_limited"


def repeated_estimate(estimates, selected):
    """Score repeated blind requests without combining evidence across replies."""
    counts = [combined_result(None, selected, estimate) for estimate in estimates]
    for count, source in counts:
        if count is None:
            return None, source
    if len({count for count, _ in counts}) != 1:
        return None, "count_disagreement"
    return counts[0]


def summarize(cases, rows):
    metrics = {}
    for mode in ("pose_count", "vlm_count", "hybrid_count"):
        shown = [row for row in rows if row[mode] is not None]
        exact = sum(row[mode] == row["expected"] for row in shown)
        metrics[mode] = {"exact_counts": exact, "displayed_counts": len(shown), "incorrect_counts": len(shown) - exact,
                         "exact_accuracy": ratio(exact, len(cases)), "coverage": ratio(len(shown), len(cases)),
                         "displayed_accuracy": ratio(exact, len(shown))}
    return metrics


def load_pose_report(path, cases):
    report = json.loads(path.read_text(encoding="utf-8"))
    expected = {(case.file, case.selected_exercise, case.reviewed_rep_count) for case in cases}
    rows = report["cases"]
    observed = {(row["file"], row["selected"], row["expected_reps"]) for row in rows}
    if report["mode"] != "counts-only" or report["errors"] or len(rows) != len(cases) or observed != expected:
        raise ValueError("use a complete counts-only pose report for the same cases, selections and counts")
    return {row["file"]: row for row in rows}


def main():
    private = FIXTURES / "private"
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--labels", type=Path, default=FIXTURES / "labels.json")
    cli.add_argument("--originals", type=Path, default=private / "originals")
    cli.add_argument("--pose-report", type=Path, default=private / "reports" / "counts-withheld-fix" / "report.json")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--structured-withheld", action="store_true",
                     help="Repeat blind native Claude requests for the pose-withheld clips only")
    args = cli.parse_args()
    structured = args.structured_withheld
    output_dir = "vlm-rep-structured" if structured else "vlm-rep-experiment"
    out = args.out or private / "reports" / output_dir / "report.json"

    load_dotenv()
    provider_name = os.getenv("LLM_PROVIDER", "").strip().lower()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if provider_name not in PROVIDERS or not api_key:
        cli.error("set the configured LLM_PROVIDER and LLM_API_KEY in the backend environment")
    if structured and provider_name != "claude":
        cli.error("native structured evaluation uses the configured Claude provider")
    cases = load_cases(args.labels, counts_only=True)
    pose = load_pose_report(args.pose_report, cases)
    targets = [case for case in cases if not structured or pose[case.file]["returned_reps"] is None]
    if not targets:
        cli.error("no pose-withheld clips to evaluate")
    prices = load_price_table(os.getenv("LLM_PRICES_FILE") or DEFAULT_PRICES_PATH)
    provider = make_llm_client(SimpleNamespace(llm_provider=provider_name, llm_api_key=api_key,
                                               llm_model=(os.getenv("LLM_MODEL") or "").strip() or None))
    # Verify the complete dataset before a billable request. Only images and time cues go into assess_clip.
    for case in cases:
        verify_original(args.originals / case.file, case.sha256)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    preserved = [{"expected": case.reviewed_rep_count, "pose_count": pose[case.file]["returned_reps"],
                  "hybrid_count": pose[case.file]["returned_reps"], "vlm_count": None}
                 for case in cases if structured and pose[case.file]["returned_reps"] is not None]
    provider_errors = False
    wall_start = perf_counter()
    video = OpenCVMediaPipeBackend()
    compressor = FfmpegCompressor()
    with tempfile.TemporaryDirectory() as temp:
        encoded = str(Path(temp) / "sample.mp4")
        for case in targets:
            start = perf_counter()
            compressor.compress(str(args.originals / case.file), encoded)
            frames = sample_frames(video._frames(encoded, 1))
            sampling = perf_counter() - start
            pose_row = pose[case.file]
            trials = [assess_clip(provider, frames, prices, structured=structured) for _ in range(2 if structured else 1)]
            provider_errors |= any(trial["reason"] == "provider_error" for trial in trials)
            if structured:
                hy_count, hy_source = repeated_estimate([trial["estimate"] for trial in trials], case.selected_exercise)
                result = {"trials": trials, "sample_timestamps": [frame.timestamp for frame in frames]}
                vlm_count = hy_count
            else:
                result = trials[0]
                estimate = result["estimate"]
                hy_count, hy_source = combined_result(pose_row["returned_reps"], case.selected_exercise, estimate)
                vlm_count = estimate["rep_count"] if estimate else None
            row = {"file": case.file, "expected": case.reviewed_rep_count, "actual_exercise": case.actual_exercise,
                   "selected_exercise": case.selected_exercise, "pose_count": pose_row["returned_reps"],
                   "pose_measured": pose_row["measured_reps"], "pose_status": pose_row["status"],
                   "vlm_count": vlm_count, "hybrid_count": hy_count,
                   "hybrid_source": hy_source, "sampled_frames": len(frames), "sampling_seconds": sampling, **result}
            rows.append(row)
            metrics = summarize(cases, preserved + rows)
            if structured:
                metrics.pop("vlm_count")  # seven pose-confirmed clips did not receive VLM requests
            report = {"provider": provider.provider, "model": provider.model, "complete": len(rows) == len(targets),
                      "wall_seconds": perf_counter() - wall_start, "metrics": metrics, "cases": rows}
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            time = sum(trial["api_seconds"] for trial in trials)
            outcomes = ", ".join(trial["reason"] or "estimate received" for trial in trials)
            print(f"{case.file}: {len(frames)} frames, {time:.1f}s API, {outcomes}", flush=True)
    print(json.dumps(report["metrics"], indent=2))
    return int(provider_errors)


if __name__ == "__main__":
    raise SystemExit(main())
