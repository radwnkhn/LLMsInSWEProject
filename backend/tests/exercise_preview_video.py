"""Evaluate real exercise footage through the upload API using local MediaPipe and deterministic coaching."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.compress import FfmpegCompressor
from app.lifts import UPPER_BODY_LIFTS
from app.main import create_app
from app.services import build_test_services
from app.video import OpenCVMediaPipeBackend
from tests.real_video_regression import DEFAULT_MODEL
from tests.helpers import signup


def evaluate(source: Path, lift: str, model: Path, trim: tuple[float, float] | None = None) -> dict:
    services = build_test_services(video=OpenCVMediaPipeBackend(model_path=str(model)),
                                   compressor=FfmpegCompressor(), test_mode=False)
    data = {"lift": lift}
    if trim is not None:
        data.update(trim_start=str(trim[0]), trim_end=str(trim[1]))
    content_type = "video/quicktime" if source.suffix.lower() == ".mov" else "video/mp4"
    with TestClient(create_app(services)) as client:
        headers, _ = signup(client)
        with source.open("rb") as video:
            upload = client.post("/uploads", headers=headers, data=data,
                                 files={"file": (source.name, video, content_type)})
        upload.raise_for_status()
        analysis_id = upload.json()["analysis_id"]
        response = client.get(f"/analyses/{analysis_id}", headers=headers)
        response.raise_for_status()
        result = response.json()
        if result["status"] != "done":
            raise RuntimeError(f"Upload analysis failed for {source.name}: {result.get('error')}")
    findings = ([result["top_fix"]] if result["top_fix"] else []) + result["other_faults"]
    annotation = result["annotated_frame"]
    with source.open("rb") as video:
        checksum = hashlib.file_digest(video, "sha256").hexdigest()
    return {
        "file": source.name, "sha256": checksum, "exercise": lift,
        "camera": result["camera_angle"], "trim": trim,
        "status": result["final_status"], "reason": result["unanalyzable_reason"],
        "returned_reps": None if result["final_status"] == "unanalyzable" else result["rep_count"],
        "rep_intervals": [(r["start_time"], r["end_time"]) for r in result["measurements"]],
        "cited_faults": {finding["fault_id"]: finding["reps"] for finding in findings},
        "annotation": {key: value for key, value in annotation.items() if key != "image_url"} if annotation else None,
        "measurements": result["measurements"],
        "not_measured": result["not_measured"], "notes": result["measurement_quality"]["notes"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exercise", choices=UPPER_BODY_LIFTS)
    parser.add_argument("videos", type=Path, nargs="+")
    parser.add_argument("--trim", nargs=2, type=float, metavar=("START", "END"))
    parser.add_argument("--pose-model", type=Path, default=Path(os.getenv("POSE_MODEL_PATH") or DEFAULT_MODEL))
    args = parser.parse_args()
    if not args.pose_model.is_file():
        parser.error("MediaPipe model is missing. Set POSE_MODEL_PATH or pass --pose-model.")
    rows = [evaluate(video, args.exercise, args.pose_model, tuple(args.trim) if args.trim else None)
            for video in args.videos]
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
