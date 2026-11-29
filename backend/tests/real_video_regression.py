"""Run the labeled-video suite with MediaPipe and either controlled or live coaching."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from dataclasses import replace
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.analyzability import LIFT_MISMATCH
from app.compress import FfmpegCompressor
from app.correction import MAX_ATTEMPTS, run_correction_loop
from app.faults import fault_ids
from app.lifts import LIFTS, Lift
from app.llm.client import make_llm_client
from app.llm.providers import PROVIDERS
from app.pipeline import analyze_set
from app.results import PASSED, build_result_view
from app.testing.fakes import RuleFollowingLLM, ScriptedLLM
from app.validator import build_validation_context
from app.video import OpenCVMediaPipeBackend

FIXTURES = Path(__file__).parent / "fixtures" / "labeled_videos"
DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "models" / "pose_landmarker_full.task"
INITIAL_FILES = frozenset({"IMG_8242.MOV", "IMG_8250.MOV", "IMG_8251.MOV", "IMG_7829.MOV", "IMG_7832.MOV",
                           "IMG_7833.MOV", "bench_daksh.mov", "bench_daksh2.mov", "deadlift_daksh.mov", "deadlift_daksh2.mov"})


class Recording(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: str
    sha256: str
    selected_exercise: Lift

    def file_problem(self) -> str | None:
        if (self.file != Path(self.file).name or "\\" in self.file or ":" in self.file
                or not self.file.lower().endswith((".mov", ".mp4"))):
            return "invalid original filename"
        if len(self.sha256) != 64 or any(char not in "0123456789abcdef" for char in self.sha256):
            return "missing or invalid SHA-256"
        return None


class CountCase(Recording):
    model_config = ConfigDict(extra="ignore", strict=True)

    actual_exercise: Lift | None
    reviewed_rep_count: int = Field(ge=0)


class Case(Recording):
    actual_exercise: Lift
    reps: int
    expected_faults: list[str]
    forbidden_faults: list[str]
    expected_status: Literal["analyzed", "unanalyzable"]
    reviewed: bool
    reviewed_rep_count: int | None = Field(default=None, ge=0)

    @property
    def mismatch(self):
        return self.selected_exercise != self.actual_exercise


def load_cases(path, *, counts_only=False):
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError("labels.json is missing or invalid") from error
    if not isinstance(raw, list) or not raw:
        raise ValueError("labels.json has no cases")
    if counts_only:
        return load_count_rows(raw)

    cases = []
    errors = []
    for index, row in enumerate(raw, 1):
        case_id = f"case {index}"
        if isinstance(row, dict) and row.get("reviewed") is not True:
            errors.append(f"{case_id}: unreviewed")
        try:
            case = Case.model_validate(row)
        except ValidationError as error:
            fields = ", ".join(".".join(map(str, item["loc"])) for item in error.errors(include_input=False))
            errors.append(f"{case_id}: missing or invalid labels ({fields})")
            continue
        cases.append(case)
        if problem := case.file_problem():
            errors.append(f"{case_id}: {problem}")
        expected, forbidden = set(case.expected_faults), set(case.forbidden_faults)
        if expected & forbidden or (expected | forbidden) - set(fault_ids(case.actual_exercise)):
            errors.append(f"{case_id}: expected/forbidden faults must be distinct existing catalog IDs")
        if (case.reps < 0 or (case.expected_status == "analyzed" and case.reps == 0)
                or (case.expected_status == "unanalyzable" and case.reps != 0)
                or (case.expected_status != "analyzed" and expected)
                or (case.mismatch and case.expected_status != "unanalyzable")):
            errors.append(f"{case_id}: inconsistent count, faults, or status")
        if (case.reviewed_rep_count is not None and (case.mismatch or
                case.expected_status == "analyzed" and case.reps != case.reviewed_rep_count)):
            errors.append(f"{case_id}: reviewed rep count conflicts with the primary case")

    if errors:
        raise ValueError("\n".join(errors))

    by_file = {name: list(rows) for name, rows in groupby(sorted(cases, key=lambda c: c.file), key=lambda c: c.file)}
    if INITIAL_FILES - by_file.keys():
        errors.append("labels.json is missing required recordings")
    for rows in by_file.values():
        if (len({c.actual_exercise for c in rows}) != 1 or len({c.sha256 for c in rows}) != 1
                or len({c.selected_exercise for c in rows}) != len(rows)):
            errors.append("a recording has duplicate selections or conflicting exercise/checksum labels")
        if sum(not c.mismatch for c in rows) != 1 or not any(c.mismatch for c in rows):
            errors.append("each recording needs a matching case and at least one wrong exercise selection")
    if not any(not c.mismatch and c.expected_status == "analyzed" for c in cases):
        errors.append("no valid reviewed exercise set is available")
    if errors:
        raise ValueError("\n".join(errors))
    return cases


def load_count_rows(raw, *, required_files=INITIAL_FILES):
    cases = {}
    for index, row in enumerate(raw, 1):
        if not isinstance(row, dict):
            raise ValueError(f"case {index}: invalid label row")
        if row.get("reviewed_rep_count") is None:
            continue
        try:
            case = CountCase.model_validate(row)
        except ValidationError as error:
            raise ValueError(f"case {index}: invalid reviewed count or exercise selection") from error
        if problem := case.file_problem():
            raise ValueError(f"case {index}: {problem}")
        if case.file in cases or case.actual_exercise not in (None, case.selected_exercise):
            raise ValueError(f"case {index}: expected one reviewed count on the primary row per recording")
        cases[case.file] = case
    missing = required_files - cases.keys()
    if missing:
        raise ValueError("missing reviewed rep counts for " + ", ".join(sorted(missing)))
    return list(cases.values())


def verify_original(path, digest):
    if not path.is_file() or path.is_symlink():
        raise ValueError("missing video")
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError("original video checksum mismatch")


def feedback_failures(outcome, coach):
    """Challenge the production validator using the payload from the actual video."""
    request = coach.requests[0]
    good = json.loads(coach.reply_for(request))
    wrong = good | {"lift": next(lift for lift in LIFTS if lift != good["lift"]), "rep_count": good["rep_count"] + 1,
                    "explanation": "Your knee hit 999°.", "other_faults": [*good["other_faults"], {
                        "fault_id": "not_in_catalog", "reps": [1],
                        "supporting_measurement": {"metric": "unknown", "rep": 1, "value": 0.0}}]}
    ctx = build_validation_context(outcome.measurements, outcome.not_measured, outcome.confirmed, None)
    result = run_correction_loop(ScriptedLLM([json.dumps(wrong), json.dumps(good)]), request, ctx)
    rejected = {issue.code for issue in result.attempts[0].issues}
    must_reject = {"lift_mismatch", "rep_count", "unknown_fault", "number_mismatch"}
    failures = []
    if result.status != "passed_after_retry" or must_reject - rejected:
        failures.append("validator did not reject and correct the controlled bad reply")
    fallback = run_correction_loop(ScriptedLLM([json.dumps(wrong)]), request, ctx)
    view = build_result_view(replace(outcome, final_status=fallback.status, correction=fallback, output=None,
                                     annotation=None, annotated_png=None), None)
    if (fallback.status != "fallback" or len(fallback.attempts) != MAX_ATTEMPTS or fallback.output is not None
            or not view["fallback_note"] or any(view[field] for field in ("top_fix", "cue", "explanation"))):
        failures.append("repeated invalid feedback did not produce the measurements-only fallback")
    return failures


def score(case, outcome, *, valid_source):
    status = "analyzed" if outcome.final_status in PASSED and outcome.output is not None else outcome.final_status
    result = build_result_view(outcome, None)
    returned_reps = 0 if status == "unanalyzable" else outcome.measurements.rep_count
    expected = set(case.expected_faults)
    confirmed = set(outcome.confirmed) if status == "analyzed" else set()
    observed = {item.fault_id for item in outcome.output.other_faults} if outcome.output else set()
    if outcome.output and outcome.output.top_fault_id:
        observed.add(outcome.output.top_fault_id)

    lift_ok = None
    if valid_source:
        if case.mismatch:
            lift_ok = (status == "unanalyzable" and (outcome.unanalyzable_reason or "").startswith(LIFT_MISMATCH)
                       and outcome.measurements.analysis_lift == case.actual_exercise)
        else:
            lift_ok = bool(status == "analyzed" and outcome.measurements.detected_lift == case.actual_exercise
                           and outcome.output.lift == case.actual_exercise)

    failures = []
    if status != case.expected_status:
        failures.append(f"expected {case.expected_status}, got {status}")
    if returned_reps != case.reps:
        failures.append(f"expected {case.reps} reps, got {returned_reps}")
    if lift_ok is False:
        failures.append("exercise classification or mismatch rejection failed")
    if confirmed != expected:
        failures.append(f"fault detection differs from labels (missing {sorted(expected - confirmed)}, extra {sorted(confirmed - expected)})")
    if observed != expected or set(case.forbidden_faults) & (confirmed | observed):
        failures.append(f"coaching faults differ from labels (missing {sorted(expected - observed)}, extra {sorted(observed - expected)})")
    if case.expected_status != "analyzed" and (outcome.output or result["cue"] or result["explanation"]):
        failures.append("coaching was shown on a case that must withhold it")
    attempts = [{"passed": attempt.passed, "issues": [issue.code for issue in attempt.issues]}
                for attempt in (outcome.correction.attempts if outcome.correction else [])]
    if any("llm_error" in attempt["issues"] for attempt in attempts):
        failures.append("provider request failed")
    return {"failures": failures, "rep_ok": returned_reps == case.reps and status == case.expected_status,
            "lift_ok": lift_ok, "true_positive_faults": len(observed & expected), "false_positive_faults": len(observed - expected),
            "missed_faults": len(expected - observed), "attempts": attempts, "status": outcome.final_status,
            "expected_reps": case.reps, "returned_reps": returned_reps, "detected_exercise": outcome.measurements.detected_lift}


def score_count(case, outcome):
    expected = case.reviewed_rep_count
    measured = outcome.measurements.rep_count
    returned = None if outcome.final_status == "unanalyzable" else measured
    return {"rep_ok": measured == expected, "expected_reps": expected, "measured_reps": measured,
            "returned_reps": returned, "status": outcome.final_status,
            "detected_exercise": outcome.measurements.detected_lift,
            "failures": [] if measured == expected else [f"expected {expected} reps, measured {measured}"]}


def run_cases(cases, originals, scratch, model, provider=None, *, counts_only=False):
    backend = OpenCVMediaPipeBackend(model_path=str(model))
    compressor = FfmpegCompressor()
    for filename, group in groupby(sorted(enumerate(cases, 1), key=lambda item: item[1].file), key=lambda item: item[1].file):
        rows = list(group)
        valid_source = not counts_only and any(not case.mismatch and case.expected_status == "analyzed" for _, case in rows)
        original = originals / filename
        encoded = scratch / "upload.mp4"
        video_error = None
        try:
            verify_original(original, rows[0][1].sha256)
            compressor.compress(str(original), str(encoded))
            info = backend.probe(str(encoded))
            frames = backend.poses(str(encoded), info, filename)
            if not frames:
                raise ValueError("no decoded frames")
        except ValueError as error:
            video_error = str(error)
        except Exception as error:
            video_error = f"video decoding or MediaPipe failed ({type(error).__name__})"

        for index, case in rows:
            identity = {"case": index, "file": case.file, "actual": case.actual_exercise, "selected": case.selected_exercise,
                        "rep_eligible": counts_only or (not case.mismatch and case.expected_status != "unanalyzable"),
                        "lift_eligible": valid_source}
            if video_error:
                yield identity | {"failures": [video_error]}, None
                continue
            try:
                coach = provider if provider is not None else RuleFollowingLLM()
                outcome = analyze_set(frames, case.selected_exercise, None, coach, info.fps,
                                      frame_loader=lambda frame: backend.frame(str(encoded), frame))
                if counts_only:
                    yield identity | score_count(case, outcome), None
                    continue
                row = score(case, outcome, valid_source=valid_source)
                if provider is None and case.expected_status == "analyzed" and outcome.output is not None:
                    row["failures"].extend(feedback_failures(outcome, coach))
                yield identity | row, outcome.output.model_dump() if provider is not None and outcome.output else None
            except Exception as error:
                yield identity | {"failures": [f"analysis failed ({type(error).__name__})"]}, None


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def report(cases, rows, errors, *, live, counts_only=False):
    def stats(group):
        classified = [row for row in group if row["lift_eligible"]]
        counted = [row for row in group if row["rep_eligible"]]
        tp = sum(row.get("true_positive_faults", 0) for row in group)
        fp = sum(row.get("false_positive_faults", 0) for row in group)
        fn = sum(row.get("missed_faults", 0) for row in group)
        return {"cases": len(group), "passed": sum(not row["failures"] for row in group),
                "exact_rep_accuracy": ratio(sum(bool(row.get("rep_ok")) for row in counted), len(counted)),
                "rep_sample_size": len(counted),
                "exercise_accuracy": ratio(sum(bool(row.get("lift_ok")) for row in classified), len(classified)),
                "exercise_sample_size": len(classified), "fault_precision": ratio(tp, tp + fp), "fault_recall": ratio(tp, tp + fn)}

    if not rows or len(rows) != len(cases):
        errors.append(f"Ran {len(rows)} of {len(cases)} validated cases. The suite requires a complete, nonempty run.")
    mode = "counts-only" if counts_only else "live" if live else "deterministic"
    exercises = sorted({c.actual_exercise or "unconfirmed" for c in cases})
    return {"passed": not errors and all(not row["failures"] for row in rows), "mode": mode,
            "videos": len({c.file for c in cases}), "metrics": stats(rows),
            "per_exercise": {lift: stats([row for row in rows if (row["actual"] or "unconfirmed") == lift]) for lift in exercises},
            "errors": errors, "cases": sorted(rows, key=lambda row: row["case"])}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--labels", type=Path, default=FIXTURES / "labels.json")
    cli.add_argument("--originals", type=Path, default=FIXTURES / "private" / "originals")
    cli.add_argument("--pose-model", type=Path, default=Path(os.getenv("POSE_MODEL_PATH") or DEFAULT_MODEL))
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--counts-only", action="store_true", help="Compare measured reps with signed-off footage counts")
    cli.add_argument("--private-feedback", type=Path, help="Optional local-only coaching JSON for human review")
    args = cli.parse_args()
    cases, rows, errors, feedback = [], [], [], {}
    try:
        cases = load_cases(args.labels, counts_only=args.counts_only)
        if not args.pose_model.is_file():
            raise ValueError("MediaPipe model is missing. Run scripts/download_pose_model.sh or set POSE_MODEL_PATH.")
        provider = None
        if args.live:
            kind, model, key = (os.getenv(name, "").strip() for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY"))
            if kind not in PROVIDERS or not model or not key:
                raise ValueError("live run needs the configured production LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY")
            provider = make_llm_client(SimpleNamespace(llm_provider=kind, llm_model=model, llm_api_key=key))
        with tempfile.TemporaryDirectory() as tmp:
            for row, output in run_cases(cases, args.originals, Path(tmp), args.pose_model, provider, counts_only=args.counts_only):
                rows.append(row)
                if args.private_feedback and output:
                    feedback[row["case"]] = output
    except ValueError as error:
        errors.extend(str(error).splitlines())
    except Exception as error:
        errors.append(f"fixture setup failed ({type(error).__name__})")

    result = report(cases, rows, errors, live=args.live, counts_only=args.counts_only)
    out = args.out or FIXTURES / "private" / "reports"
    if args.counts_only and args.out is None:
        out /= "counts"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    label = "videos with reviewed rep counts" if args.counts_only else "reviewed videos"
    lines = [f"# Real-video regression ({result['mode']})", "", f"**{'PASS' if result['passed'] else 'FAIL'}**",
             f"{result['videos']} {label}, {len(rows)} evaluated cases.", ""]
    if args.counts_only:
        withheld = sum(row.get("status") == "unanalyzable" for row in rows)
        lines.extend(["Accuracy compares internal measurements with the signed-off footage counts.",
                      f"The app withheld counts on {withheld} recordings. Exercise, faults, and outcome expectations remain unscored.", ""])
    for name, metrics in {"Overall": result["metrics"], **result["per_exercise"]}.items():
        lines.append(f"- {name}. {metrics['passed']}/{metrics['cases']} passed. " + ", ".join(
            f"{metric.replace('_', ' ')} {'n/a' if value is None else f'{value:.1%}'}"
            for metric, value in metrics.items() if metric.endswith(("accuracy", "precision", "recall"))))
    if errors:
        lines.extend(["", "## Setup failures", "", *(f"- {error}" for error in errors)])
    if result["cases"]:
        lines.extend(["", "## Cases", ""])
        for row in result["cases"]:
            status = "FAIL" if row["failures"] else "PASS"
            if args.counts_only and "measured_reps" in row:
                shown = row["returned_reps"] if row["returned_reps"] is not None else "withheld"
                detail = f"Expected {row['expected_reps']}, measured {row['measured_reps']}, shown {shown}"
            else:
                detail = ". ".join(row["failures"]) if row["failures"] else f"{row['returned_reps']} reps"
            lines.append(f"- {status} {row['file']} ({row['selected']}). {detail}.")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.private_feedback:
        args.private_feedback.write_text(json.dumps(feedback, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
