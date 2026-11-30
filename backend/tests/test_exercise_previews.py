"""Preview mechanics and compatibility with the unmodified validation rules."""
import math
from dataclasses import replace

import numpy as np
import pytest

from app.faults import FAULTS, METRICS
from app.lifts import LIFTS
from app.llm.schema import coach_output_json_schema, validate_output_dict
from app.measure import RepSegment
from app.pipeline import analyze_set
from app.pose import FrameReference, Landmark, PoseFrame
from app.results import build_result_view
from app.testing.fakes import FakeVideoBackend, RuleFollowingLLM, SequenceLLM
from app.testing.synthetic import RepSpec, SetSpec, make_frames
from app.upper_body_exercises import Sample, _observed_runs, _reps_in_run
from tests.helpers import make_admin, signup, upload_ok

CURL, PUSHUP, RAISE = "bicep_curl", "push_up", "lateral_raise"
LIFTS_AND_FAULTS = [
    (CURL, ("curl_upper_arm_moves", "curl_incomplete_lowering")),
    (PUSHUP, ("push_up_shallow", "push_up_hips_out_of_line")),
    (RAISE, ("raise_below_target", "raise_elbows_fold")),
]


def _limb(origin, length, angle):
    radians = math.radians(angle)
    return origin[0] + length * math.sin(radians), origin[1] + length * math.cos(radians)


def _frame(lift, progress, fault):
    points = {}
    for side, sign in (("left", -1), ("right", 1)):
        shoulder = (0.5 + sign * 0.01, 0.32)
        hip = (shoulder[0], 0.56)
        knee, ankle = (shoulder[0], 0.74), (shoulder[0], 0.91)
        if lift == CURL:
            upper_arm = 33 * progress if fault else 0
            elbow_angle = (140 if fault else 170) - 95 * progress
            elbow = _limb(shoulder, 0.12, upper_arm)
            wrist = _limb(elbow, 0.12, upper_arm + 180 - elbow_angle)
        elif lift == PUSHUP:
            angle = 170 - (52 if fault else 91) * progress
            half = math.radians(angle / 2)
            wrist = (0.69 + sign * 0.01, 0.73)
            shoulder = (wrist[0], wrist[1] - 0.26 * math.sin(half))
            elbow = (wrist[0] - 0.13 * math.cos(half), (wrist[1] + shoulder[1]) / 2)
            ankle = (0.13 + sign * 0.01, 0.72)
            hip_y = (shoulder[1] + ankle[1]) / 2
            hip = (0.41 + sign * 0.01, hip_y + (0.09 * progress if fault else 0))
            knee = ((hip[0] + ankle[0]) / 2, (hip[1] + ankle[1]) / 2)
        else:
            shoulder, hip = (0.5 + sign * 0.10, 0.32), (0.5 + sign * 0.08, 0.56)
            knee, ankle = (hip[0], 0.74), (hip[0], 0.91)
            arm_raise = (62 if fault else 90) * progress
            elbow = _limb(shoulder, 0.12, sign * arm_raise)
            wrist = _limb(elbow, 0.12, sign * (arm_raise - (12 + (49 * progress if fault else 0))))
        for name, point in zip(("shoulder", "elbow", "wrist", "hip", "knee", "ankle"),
                               (shoulder, elbow, wrist, hip, knee, ankle)):
            points[f"{side}_{name}"] = Landmark(*point, 1)
    return points


def _set(lift, *, fault=False, partial=False, n=3):
    cycle = [0.] * 6 + [math.sin(math.pi * i / 48) ** 2 for i in range(49)] + [0.] * 6
    progress = cycle * n + (cycle[:30] if partial else [])
    return [PoseFrame(i, i * 0.04, _frame(lift, p, fault)) for i, p in enumerate(progress)]


def _image(_):
    return np.arange(64 * 64 * 3, dtype=np.uint8).reshape((64, 64, 3))


def _preview(frames, lift, llm, frame_loader=_image, note=None):
    return analyze_set(frames, lift, note, llm, 25, frame_loader=frame_loader)


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_preview_returns_only_complete_reps_with_grounded_coaching(lift, faults):
    coach = RuleFollowingLLM()
    outcome = _preview(_set(lift, fault=True, partial=True), lift, coach)
    assert outcome.final_status == "passed_first_try"
    assert outcome.measurements.rep_count == 3
    assert list(outcome.confirmed) == list(faults)
    assert all(reps == [1, 2, 3] for reps in outcome.confirmed.values())
    result = build_result_view(outcome, None)
    assert result["top_fix"]["fault_id"] == faults[0]
    assert len(result["measurement_columns"]) == 2
    assert result["annotated_frame"] is not None
    assert len(result["cue"].split()) <= 12
    assert coach_output_json_schema(lift, outcome.catalog)["properties"]["lift"]["enum"] == [lift]
    assert "selected exercise" in coach.requests[0].system
    assert validate_output_dict(outcome.output.model_dump(), lift="squat")[0] is None


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_preview_accepts_clean_sets_without_inventing_faults(lift, faults):
    outcome = _preview(_set(lift), lift, RuleFollowingLLM())
    assert outcome.final_status == "passed_first_try"
    assert outcome.measurements.rep_count == 3
    assert outcome.confirmed == {}
    assert build_result_view(outcome, None)["no_major_issues"]


@pytest.mark.parametrize("lift", [CURL, RAISE])
def test_upper_body_crop_with_visible_hips_and_arms_can_be_analyzed(lift):
    frames = _set(lift, fault=True)
    for frame in frames:
        frame.landmarks = {name: point for name, point in frame.landmarks.items()
                           if not name.endswith(("knee", "ankle"))}
    outcome = _preview(frames, lift, RuleFollowingLLM())
    assert outcome.final_status == "passed_first_try"
    assert outcome.measurements.rep_count == 3
    assert outcome.annotation is not None


def test_brief_wrist_occlusion_at_a_raise_turn_keeps_rep_but_withholds_elbow_check():
    frames = _set(RAISE, fault=True)
    for frame in frames[25:36]:
        frame.landmarks.pop("right_wrist")
    outcome = _preview(frames, RAISE, RuleFollowingLLM())
    assert outcome.measurements.rep_count == 3
    assert outcome.confirmed["raise_elbows_fold"] == [2, 3]
    assert outcome.measurements.reps[0].metrics["raise_peak_elbow_deg"] is None
    assert outcome.measurements.reps[0].metrics["raise_peak_elevation_deg"] is not None


def test_raise_outward_travel_can_peak_before_arm_elevation(monkeypatch):
    motion = [16, 17, 25, 40, 61, 78, 92, 104, 94, 74, 53, 37, 24, 19, 18]
    travel = [.13, .14, .18, .24, .32, .39, .37, .31, .33, .38, .31, .25, .18, .15, .14]
    frames = [PoseFrame(i, i / 15, None) for i in range(len(motion))]
    samples = [Sample(angle, 1, distance, 165) for angle, distance in zip(motion, travel)]
    monkeypatch.setattr("app.upper_body_exercises.count_reps", lambda *args, **kwargs: [RepSegment(0, 7, 14)])

    reps = list(_reps_in_run(frames, samples, RAISE, 0, len(frames)))

    assert len(reps) == 1
    assert reps[0].metrics["raise_peak_elevation_deg"] == 104


def test_push_up_can_use_observed_rest_just_before_the_smoothed_candidate(monkeypatch):
    frames = [PoseFrame(i, i / 30, None) for i in range(28)]
    motion = [25] * 8 + [46, 60, 75, 91, 104, 110, 107, 98, 87, 74, 63, 50, 37, 25] + [20] * 6
    samples = [Sample(angle, 1, angle / 170 - 1.0, 8) for angle in motion]
    monkeypatch.setattr("app.upper_body_exercises.count_reps", lambda *args, **kwargs: [RepSegment(8, 13, 23)])

    reps = list(_reps_in_run(frames, samples, PUSHUP, 0, len(frames)))

    assert len(reps) == 1
    assert reps[0].start_frame < 8
    assert reps[0].turn_frame == 13


@pytest.mark.parametrize(("end", "expected"), [(157, [(0, 2)]), (158, [(0, 1), (1, 2)])])
def test_upper_body_tracking_uses_the_existing_gap_limit_at_video_frame_precision(end, expected):
    frames = [PoseFrame(151, 151 / 30, None), PoseFrame(end, end / 30, None)]
    samples = [Sample(45, 1, -.5, 10)] * len(frames)
    assert list(_observed_runs(frames, samples)) == expected


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_preview_withholds_for_wrong_camera_view(lift, faults):
    frames = _set(lift)
    left_offset = 0.075 if lift == RAISE else -0.11
    for frame in frames:
        frame.landmarks = {
            name: Landmark(point.x + (left_offset if name.startswith("left_") else -left_offset),
                           point.y, point.confidence)
            for name, point in frame.landmarks.items()
        }
    coach = RuleFollowingLLM()
    outcome = _preview(frames, lift, coach)
    assert outcome.final_status == "unanalyzable"
    view = "front" if lift == RAISE else "side"
    assert outcome.measurements.segmentation_notes[0].startswith(f"Film from the {view}")
    assert coach.calls == 0


def test_portrait_recording_uses_pixel_geometry_to_accept_a_side_view_curl():
    frames = _set(CURL)
    for frame in frames:
        frame.source = FrameReference(600, 1000, b"")
        frame.landmarks = {
            name: Landmark(
                0.5 + (point.x - 0.5 + (-0.017 if name.startswith("left_") else 0.017)) / 0.6,
                point.y, point.confidence,
            )
            for name, point in frame.landmarks.items()
        }
    from app.measure import measure_set

    measured = measure_set(frames, CURL, 25)
    assert measured.camera_angle == "side"
    assert measured.rep_count == 3


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_preview_withholds_for_internal_occlusion_and_unrelated_motion(lift, faults):
    frames = _set(lift)
    for i in range(70, 110):
        frames[i] = replace(frames[i], foreground_joints=frozenset(
            joint for joint in frames[i].landmarks if not joint.endswith(("elbow", "wrist"))
        ))
    coach = RuleFollowingLLM()
    assert _preview(frames, lift, coach).final_status == "unanalyzable"
    wrong_lift = PUSHUP if lift != PUSHUP else CURL
    assert _preview(_set(wrong_lift), lift, coach).final_status == "unanalyzable"
    assert coach.calls == 0


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_short_wrist_dropout_preserves_count_and_requires_visible_joints_for_form(lift, faults):
    frames = _set(lift, fault=True)
    missing = {29, 30, 31}
    for index in missing:
        frame = frames[index]
        frame.foreground_joints = frozenset(name for name in frame.landmarks if not name.endswith("wrist"))
    outcome = _preview(frames, lift, RuleFollowingLLM())
    assert outcome.measurements.rep_count == 3
    first, *others = outcome.measurements.reps
    assert first.worst_frames.keys() < others[0].worst_frames.keys()
    if lift == RAISE:
        assert first.worst_frames == {"raise_peak_elevation_deg": 30}
    else:
        assert not missing.intersection(first.worst_frames.values())


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
def test_exercise_uploads_support_results_annotations_history_and_comparison(client, services, lift, faults):
    assert lift in LIFTS
    label = {CURL: "Bicep Curl", PUSHUP: "Push-up", RAISE: "Lateral Raise"}[lift]
    services.video = FakeVideoBackend(lambda filename: _set(lift, fault=filename == "form.mp4"), fps=25, duration=12)
    headers, _ = signup(client)
    first = upload_ok(client, headers, lift=lift, filename="form.mp4")
    second = upload_ok(client, headers, lift=lift, filename="clean.mp4")
    result = client.get(f"/analyses/{first}", headers=headers).json()
    assert result["lift_label"] == label
    assert result["final_status"] == "passed_first_try"
    assert result["rep_count"] == 3
    assert result["top_fix"]["fault_id"] == faults[0]
    assert result["annotated_frame"]["image_url"]
    assert result["pose_overlay"]
    assert {column["metric"] for column in result["measurement_columns"]} == set(METRICS[lift])

    history = client.get("/history", params={"lift": lift}, headers=headers)
    assert history.status_code == 200
    assert {row["lift"] for row in history.json()["items"]} == {lift}
    assert {row["lift_label"] for row in history.json()["items"]} == {label}
    assert len(history.json()["items"]) == 2
    comparison = client.get("/comparisons", params={"first_id": first, "second_id": second}, headers=headers)
    assert comparison.status_code == 200
    report = comparison.json()
    assert {row["metric"] for row in report["metrics"]} == {"rep_count", *METRICS[lift]}
    assert all(row["older"] is not None and row["newer"] is not None for row in report["metrics"])
    assert report["fault_comparison"]["status"] == "not_detected"


def test_admin_surface_exposes_the_registered_exercise_catalog(client, services):
    admin, _ = make_admin(client, services)
    response = client.get("/admin/faults", headers=admin)
    assert response.status_code == 200
    groups = {item["lift"]: item for item in response.json()["lifts"]}
    for lift, faults in LIFTS_AND_FAULTS:
        assert tuple(fault["id"] for fault in groups[lift]["faults"]) == faults
        assert list(FAULTS[lift]) == [fault for fault in services.repo.list_faults() if fault.lift == lift]


def test_public_upload_withholds_unreliable_exercise_and_does_not_coach(client, services):
    frames = _set(RAISE)
    for frame in frames:
        frame.landmarks.pop("left_wrist")
    services.video = FakeVideoBackend(frames, fps=25, duration=12)
    headers, _ = signup(client)
    analysis_id = upload_ok(client, headers, lift=RAISE)
    result = client.get(f"/analyses/{analysis_id}", headers=headers).json()
    assert result["final_status"] == "unanalyzable"
    assert result["rep_count"] == 0 and result["top_fix"] is None and result["annotated_frame"] is None
    assert services.llm.calls == 0


def test_preview_keeps_fallbacks_and_pain_referrals():
    frames = _set(CURL, fault=True)
    with_images = _preview(frames, CURL, SequenceLLM(["invalid", "pass"]), note="My elbow hurts")
    assert with_images.final_status == "passed_after_retry"
    assert with_images.output.professional_recommendation
    without_images = _preview(frames, CURL, RuleFollowingLLM(), frame_loader=None)
    result = build_result_view(without_images, None)
    assert result["rep_count"] == 3
    assert result["final_status"] == "fallback"
    assert result["measurements"] == []


@pytest.mark.parametrize(("lift", "faults"), LIFTS_AND_FAULTS)
@pytest.mark.parametrize("existing", ["squat", "deadlift", "bench_press", "overhead_press", "romanian_deadlift"])
def test_preview_refuses_existing_exercises_selected_under_new_ids(lift, faults, existing):
    frames = make_frames(SetSpec(lift=existing, reps=[RepSpec()] * 3))
    coach = RuleFollowingLLM()
    assert _preview(frames, lift, coach).final_status == "unanalyzable"
    assert coach.calls == 0
