"""Upload limits and the background job that analyzes an uploaded video."""
from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import httpx

from app.faults import FaultCatalog
from app.measure import RepMeasurement
from app.overlay import build_pose_overlay
from app.pipeline import analyze_set
from app.pose import PoseFrame
from app.results import build_result_view
from app.video import VideoBackend

log = logging.getLogger(__name__)

MAX_DURATION_SECONDS = 60
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
VIDEO_TYPES = {".mp4": "video/mp4", ".mov": "video/quicktime"}
TYPE_MESSAGE = "Please upload an MP4 or MOV video"
DURATION_MESSAGE = "Videos must be 60 seconds or shorter"
SIZE_MESSAGE = "Videos must be 200 MB or smaller"
UNREADABLE_MESSAGE = "We couldn't read that video. Please try another file."
STORAGE_MESSAGE = "We couldn't save your video. Please try again."
BLURRED_REUPLOAD_MESSAGE = "Upload the original video again to retry this blurred analysis."


@dataclass(frozen=True)
class PreparedPoses:
    fps: float
    frames: list[PoseFrame]


def read_poses(video: VideoBackend, path: str, filename: str,
               trim_start: float | None, trim_end: float | None) -> PreparedPoses:
    info = video.probe(path)
    selection = {} if trim_start is None else {"start_time": trim_start, "end_time": trim_end}
    return PreparedPoses(info.fps, video.poses(path, info, filename, **selection))


def video_extension(filename: str | None) -> str | None:
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if ext in VIDEO_TYPES else None


def process_analysis(services, analysis_id: str, prepared: PreparedPoses | None = None,
                     local_path: str | None = None) -> None:
    """Runs the full pipeline for one analysis and stores everything it produced.

    `local_path` is the stored video's bytes already on this server (from the upload), so the job doesn't download
    it back from storage. The job owns that file and removes it. A retry passes none and downloads the video.
    """
    repo, storage = services.repo, services.storage
    analysis = repo.get_analysis(analysis_id)
    upload = repo.get_upload(analysis.upload_id)
    path = local_path
    try:
        repo.update_analysis(analysis_id, status="processing", processing_stage="measuring")
        # US-25: the saved fault list as it is now; admin changes made while this runs apply to later analyses.
        catalog = FaultCatalog(repo.list_faults())
        if path is None:
            with tempfile.NamedTemporaryFile(suffix=os.path.splitext(upload.video_path)[1], delete=False) as f:
                path = f.name
                f.write(storage.download(upload.video_path))
        poses = prepared or read_poses(services.video, path, upload.filename, upload.trim_start, upload.trim_end)
        frames = poses.frames
        outcome = analyze_set(frames, analysis.lift, upload.note, services.llm, fps=poses.fps,
                              frame_loader=lambda i: services.video.frame(path, i),
                              on_stage=lambda stage: repo.update_analysis(analysis_id, processing_stage=stage),
                              catalog=catalog)

        frame_path = None
        if outcome.annotated_png:
            candidate_path = f"frames/{analysis.user_id}/{analysis_id}.png"
            try:
                storage.upload(candidate_path, outcome.annotated_png, "image/png")
                frame_path = candidate_path
            except (httpx.HTTPError, OSError):
                log.warning("Could not store evidence for analysis %s", analysis_id, exc_info=True)
                outcome = replace(outcome, final_status="fallback", evidence_unreliable=True, output=None,
                                  confirmed={}, annotation=None, annotated_png=None)
        reps = outcome.measurements.reps if outcome.final_status != "unanalyzable" else []
        if outcome.evidence_unreliable:
            reps = [replace(rep, metrics={}, worst_frames={}) for rep in reps]
        repo.save_rep_measurements(analysis_id, reps)
        if outcome.correction:
            for a in outcome.correction.attempts:
                repo.save_llm_attempt(analysis_id, a.attempt_number, a.output_text, a.input_tokens, a.output_tokens,
                                      a.issues, provider=a.provider, model=a.model)
        result = build_result_view(outcome, upload.note)
        if services.test_mode:
            result["measurement_quality"]["notes"].append("Test mode uses simulated pose landmarks and form feedback.")
        result["analysis_range"] = (None if upload.trim_start is None else
                                    {"start_time": upload.trim_start, "end_time": upload.trim_end})
        result["pose_overlay"] = None if outcome.evidence_unreliable else build_pose_overlay(frames)
        repo.update_analysis(
            analysis_id, status="done", processing_stage=None, final_status=outcome.final_status,
            rep_count=outcome.measurements.rep_count if outcome.final_status != "unanalyzable" else 0,
            camera_angle=result["camera_angle"],
            top_fault_id=(result["top_fix"] or {}).get("fault_id"), result=result,
            unanalyzable_reason=outcome.unanalyzable_reason, frame_path=frame_path,
            completed_at=datetime.now(timezone.utc),
        )
    except Exception as err:  # the job must never leave an analysis stuck in "processing"
        log.exception("analysis %s failed", analysis_id)
        error = BLURRED_REUPLOAD_MESSAGE if prepared is not None else str(err) or err.__class__.__name__
        repo.update_analysis(analysis_id, status="failed", processing_stage=None, error=error,
                             completed_at=datetime.now(timezone.utc))
    finally:
        if path and os.path.exists(path):
            os.unlink(path)


def rep_measurements_view(reps: list[RepMeasurement]) -> list[dict]:
    return [r.to_view() for r in reps]
