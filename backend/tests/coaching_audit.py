"""Replay coaching on private, reviewed recordings with a controlled or live provider."""

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from app.compress import FfmpegCompressor
from app.config import load_dotenv
from app.lifts import ORIGINAL_LIFTS
from app.llm.client import make_llm_client
from app.llm.providers import PROVIDERS
from app.pipeline import analyze_set
from app.pricing import DEFAULT_PRICES_PATH, load_price_table
from app.results import PASSED, build_result_view
from app.testing.fakes import RuleFollowingLLM
from app.video import OpenCVMediaPipeBackend
from tests.real_video_regression import DEFAULT_MODEL, FIXTURES, load_cases, load_count_rows, verify_original


class TimedCoach:
    def __init__(self, provider):
        self.client = provider
        self.provider = provider.provider
        self.model = provider.model
        self.seconds = []

    def complete(self, request):
        start = perf_counter()
        try:
            return self.client.complete(request)
        finally:
            self.seconds.append(round(perf_counter() - start, 3))


def load_held_out_cases(path, original_hashes):
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError("held-out labels.json is missing or invalid") from error
    if not isinstance(rows, list) or not all(isinstance(row, dict) and row.get("reviewed") is True for row in rows):
        raise ValueError("held-out recordings must all have independently reviewed labels")
    cases = load_count_rows(rows, required_files=frozenset())
    if len(cases) != len(rows) or Counter(case.actual_exercise for case in cases) != {lift: 2 for lift in ORIGINAL_LIFTS}:
        raise ValueError("provide reviewed counts for two recordings of each supported exercise")
    hashes = {case.sha256 for case in cases}
    if len(hashes) != len(cases) or hashes & original_hashes:
        raise ValueError("held-out videos must be distinct from each other and from the originals")
    return cases


def run_audit(cases, originals, model_path, client, prices, out):
    for case in cases:
        verify_original(originals / case.file, case.sha256)
    out.mkdir(parents=True, exist_ok=True)
    video = OpenCVMediaPipeBackend(model_path=str(model_path))
    compressor = FfmpegCompressor()
    rows = []
    wall_start = perf_counter()
    with tempfile.TemporaryDirectory() as tmp:
        encoded = str(Path(tmp) / "upload.mp4")
        for case in cases:
            start = perf_counter()
            compressor.compress(str(originals / case.file), encoded)
            info = video.probe(encoded)
            frames = video.poses(encoded, info, case.file)
            if not frames:
                raise ValueError(f"no pose frames decoded from {case.file}")
            timed = TimedCoach(client)
            outcome = analyze_set(frames, case.selected_exercise, None, timed, info.fps,
                                  frame_loader=lambda index: video.frame(encoded, index))
            result = build_result_view(outcome, None)
            attempts = []
            for attempt, seconds in zip(outcome.correction.attempts if outcome.correction else [], timed.seconds):
                attempts.append({"number": attempt.attempt_number, "passed": attempt.passed,
                                 "seconds": seconds, "output": attempt.output_text,
                                 "issues": [{"code": i.code, "message": i.message} for i in attempt.issues],
                                 "input_tokens": attempt.input_tokens, "output_tokens": attempt.output_tokens,
                                 "cost_usd": prices.cost(attempt.model, attempt.input_tokens, attempt.output_tokens)})
            annotation = None
            if outcome.annotated_png:
                annotation = f"{case.file}.png"
                (out / annotation).write_bytes(outcome.annotated_png)
            rows.append({"file": case.file, "selected": case.selected_exercise, "expected_rep_count": case.reviewed_rep_count,
                         "status": outcome.final_status, "count_only": outcome.measurements.rep_count_only,
                         "detected_exercise": outcome.measurements.detected_lift, "confirmed": outcome.confirmed,
                         "result": result, "attempts": attempts, "annotation_file": annotation,
                         "seconds": round(perf_counter() - start, 3)})
            print(f"{case.file} {outcome.final_status} ({len(attempts)} coaching calls)", flush=True)
            eligible = [row for row in rows if row["attempts"]]
            calls = [a for row in eligible for a in row["attempts"]]
            report = {"provider": client.provider, "model": client.model, "complete": len(rows) == len(cases),
                      "wall_seconds": round(perf_counter() - wall_start, 3), "videos": len(rows),
                      "full_results": sum(row["status"] in PASSED for row in rows),
                      "limited_results": sum(row["status"] == "fallback" for row in rows),
                      "rejected_results": sum(row["status"] == "unanalyzable" for row in rows),
                      "coaching_eligible": len(eligible), "first_attempt_passed": sum(row["attempts"][0]["passed"] for row in eligible),
                      "retried_cases": sum(len(row["attempts"]) > 1 for row in eligible),
                      "api_seconds": sum(call["seconds"] for call in calls),
                      "known_cost_usd": sum(call["cost_usd"] for call in calls if call["cost_usd"] is not None),
                      "unknown_cost_calls": sum(call["cost_usd"] is None for call in calls), "cases": rows}
            (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--video", action="append", help="limit a follow-up audit to a named original fixture")
    source.add_argument("--held-out", action="store_true", help="use private/held-out labels and originals")
    cli.add_argument("--controlled", action="store_true", help="replay locally without sending frames to a provider")
    args = cli.parse_args()
    load_dotenv()
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    key = os.getenv("LLM_API_KEY", "").strip()
    model_path = Path(os.getenv("POSE_MODEL_PATH") or DEFAULT_MODEL)
    if not model_path.is_file():
        cli.error("the configured pose model is required")
    if not args.controlled and (provider not in PROVIDERS or not key):
        cli.error("the configured live provider and key are required")
    prices = load_price_table(os.getenv("LLM_PRICES_FILE") or DEFAULT_PRICES_PATH)
    client = RuleFollowingLLM() if args.controlled else make_llm_client(SimpleNamespace(
        llm_provider=provider, llm_api_key=key, llm_model=(os.getenv("LLM_MODEL") or "").strip() or None))
    cases = load_cases(FIXTURES / "labels.json", counts_only=True)
    directory = FIXTURES / "private"
    if args.held_out:
        directory /= "held-out"
        try:
            cases = load_held_out_cases(directory / "labels.json", {case.sha256 for case in cases})
        except ValueError as error:
            cli.error(str(error))
    elif args.video:
        selected = set(args.video)
        cases = [case for case in cases if case.file in selected]
        if len(cases) != len(selected):
            cli.error("each --video must name an original fixture in labels.json")
    run_audit(cases, directory / "originals", model_path, client, prices, args.out)


if __name__ == "__main__":
    main()
