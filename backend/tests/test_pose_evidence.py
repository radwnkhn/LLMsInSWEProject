from dataclasses import replace

import cv2
import numpy as np
import pytest

from app.measure import measure_set
from app.pipeline import analyze_set
from app.results import build_result_view
from app.testing.fakes import RuleFollowingLLM
from app.testing.synthetic import squat
from app.video import VideoUnreadable


def source_image(index):
    image = np.full((180, 320, 3), (36, 80, 125), np.uint8)
    image[100:, :, 0] = 135 + index % 20
    return image


def test_annotation_keeps_original_pixels_and_uses_one_source_read_per_frame():
    frames = squat(5, torso_bump={4: 25})
    reads = []

    def load(index):
        reads.append(index)
        return source_image(index)

    outcome = analyze_set(frames, "squat", None, RuleFollowingLLM(), 30, frame_loader=load)
    decoded = cv2.imdecode(np.frombuffer(outcome.annotated_png, np.uint8), cv2.IMREAD_COLOR)
    index = outcome.annotation.frame_index
    assert reads.count(index) == 1
    np.testing.assert_array_equal(decoded[140:, :60], source_image(index)[140:, :60])


@pytest.mark.parametrize("problem", ["blank", "read", "size", "stale", "off_athlete", "jump", "low_confidence", "wrong_rep"])
def test_rejected_evidence_preserves_reps_and_suppresses_personalized_feedback(problem, monkeypatch):
    from app import pipeline
    from app.pose import FrameReference

    frames = squat(5, torso_bump={4: 25})
    measurement = measure_set(frames, "squat", 30)
    rep = measurement.reps[3]
    index = rep.worst_frames["torso_lean_increase_deg"]
    frames[index] = replace(frames[index], source=FrameReference.from_image(source_image(index)))
    if problem == "off_athlete":
        frames[index].foreground_joints = frozenset(name for name in frames[index].landmarks if not name.endswith("shoulder"))
    if problem == "low_confidence":
        for name in ("left_shoulder", "right_shoulder"):
            frames[index].landmarks[name] = replace(frames[index].landmarks[name], confidence=0.2)
    if problem == "jump":
        for name in ("left_shoulder", "right_shoulder"):
            frames[index].landmarks[name] = replace(frames[index].landmarks[name], x=0.97, y=0.05)
    if problem == "wrong_rep":
        rep.worst_frames["torso_lean_increase_deg"] = measurement.reps[0].turn_frame
    monkeypatch.setattr(pipeline, "measure_set", lambda *_: measurement)

    def load(i):
        if i != index:
            return source_image(i)
        if problem == "blank":
            return np.zeros_like(source_image(i))
        if problem == "read":
            raise VideoUnreadable("decoder failed")
        if problem == "size":
            return cv2.resize(source_image(i), (640, 360))
        if problem == "stale":
            return source_image(i + 1)
        return source_image(i)

    coach = RuleFollowingLLM()
    outcome = analyze_set(frames, "squat", None, coach, 30, frame_loader=load)
    view = build_result_view(outcome, None)
    assert outcome.final_status == "fallback"
    assert view["rep_count"] == 5
    assert not coach.calls
    assert view["top_fix"] is None and view["annotated_frame"] is None and outcome.annotated_png is None
    assert not view["measurements"] and "pose tracking" in view["fallback_note"].lower()


def test_overlay_hides_a_high_confidence_landmark_outside_the_athlete_mask():
    from app.overlay import build_pose_overlay

    frames = squat(1)
    frame = frames[0]
    frame.foreground_joints = frozenset(name for name in frame.landmarks if name != "left_wrist")
    overlay = build_pose_overlay(frames)
    index = overlay["joint_names"].index("left_wrist")
    assert overlay["frames"][0]["points"][index] is None


def test_an_off_athlete_rep_is_not_cited_when_another_rep_has_valid_evidence():
    frames = squat(5, torso_bump={3: 25, 4: 25})
    reps = measure_set(frames, "squat", 30).reps
    bad_index = reps[3].worst_frames["torso_lean_increase_deg"]
    bad_frame = frames[bad_index]
    bad_frame.foreground_joints = frozenset(name for name in bad_frame.landmarks if not name.endswith("shoulder"))

    outcome = analyze_set(frames, "squat", None, RuleFollowingLLM(), 30, frame_loader=source_image)
    assert outcome.output.fault_reps == [3]
    assert outcome.annotation.frame_index == reps[2].worst_frames["torso_lean_increase_deg"]


def test_without_a_frame_loader_there_is_no_placeholder_coaching():
    coach = RuleFollowingLLM()
    outcome = analyze_set(squat(3, torso_bump={2: 25}), "squat", None, coach, 30)
    assert outcome.evidence_unreliable and outcome.measurements.rep_count == 3
    assert not coach.calls and outcome.annotated_png is None


def test_annotation_storage_failure_keeps_the_count_and_reopens_without_feedback(client, services, monkeypatch):
    from tests.helpers import signup, upload_ok

    upload = services.storage.upload

    def fail_frame(path, data, content_type):
        if path.startswith("frames/"):
            raise OSError("frame upload failed")
        upload(path, data, content_type)

    monkeypatch.setattr(services.storage, "upload", fail_frame)
    headers, _ = signup(client)
    analysis_id = upload_ok(client, headers)
    response = client.get(f"/analyses/{analysis_id}", headers=headers).json()
    assert response["status"] == "done" and response["final_status"] == "fallback"
    assert response["rep_count"] == 5
    assert all(response[key] is None for key in ("top_fix", "annotated_frame", "pose_overlay"))
    assert all(not rep.metrics for rep in services.repo.list_rep_measurements(analysis_id))


def test_portrait_rotation_and_resized_pose_input_share_the_source_image(tmp_path):
    import subprocess
    import imageio_ffmpeg

    from app.pose import FrameReference, PoseFrame
    from app.video import OpenCVMediaPipeBackend

    path = tmp_path / "wide.mp4"
    rotated = tmp_path / "rotated.mov"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (960, 720))
    image = np.full((720, 960, 3), (8, 25, 140), np.uint8)
    image[:, :200] = (134, 80, 10)
    for _ in range(4):
        writer.write(image)
    writer.release()
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-display_rotation", "90",
                    "-i", str(path), "-c", "copy", str(rotated)], check=True)

    class Estimator:
        def estimate(self, images, fps):
            self.shapes = [image.shape for image in images]
            return [PoseFrame(i, i / fps, None) for i in range(len(self.shapes))]

    estimator = Estimator()
    backend = OpenCVMediaPipeBackend(estimator=estimator)
    pose = backend.poses(str(rotated), backend.probe(str(rotated)), rotated.name)[0]
    found = backend.frame(str(rotated), pose.index)
    assert found.shape[:2] == (960, 720)
    assert estimator.shapes[0][:2] == (853, 640)
    assert pose.source == FrameReference.from_image(found)
    assert found[30, 300, 0] != found[900, 300, 0]
