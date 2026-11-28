"""US-06 regression: exercise evidence, rather than a whole-clip hip range, defines squat reps."""
import math
from dataclasses import replace

import numpy as np
import pytest

from app.analyzability import BODY_NOT_VISIBLE, NO_REPS
from app.measure import count_reps, height_signal, measure_set
from app.pipeline import analyze_set
from app.results import build_result_view
from app.testing.fakes import RuleFollowingLLM, SpyLLM, synthetic_image
from app.testing.synthetic import HOLD, MOVE, REST, RepSpec, SetSpec, make_frames, squat, standing_still
from app.validator import build_validation_context, validate
from tests.helpers import coach_output
from tests.segmentation_sequences import forward_bend, join, red_team_hypothesis, walking


def test_us06_two_squats_and_a_bend_with_an_occluded_hip_error_count_exactly_two():
    frames = red_team_hypothesis()
    measured = measure_set(frames, "squat", 30)
    assert measured.rep_count == 2
    squat_end = len(make_frames(SetSpec(reps=[RepSpec(depth_deg=45), RepSpec(depth_deg=45)])))
    assert all(rep.end_frame < squat_end for rep in measured.reps)


@pytest.mark.parametrize("before", [True, False])
def test_us06_walking_before_or_after_is_excluded(before):
    frames = join(walking(), squat(2)) if before else join(squat(2), walking())
    m = measure_set(frames, "squat", 30)
    assert m.rep_count == 2
    if before:
        assert m.reps[0].start_frame >= len(walking())
    else:
        assert m.reps[-1].end_frame < len(squat(2))


def test_us06_five_squats_and_standing_pauses_remain_five_complete_reps():
    assert measure_set(squat(5), "squat", 30).rep_count == 5
    paused = join(squat(1), standing_still(150), squat(1), standing_still(90), squat(3))
    m = measure_set(paused, "squat", 30)
    assert m.rep_count == 5
    assert m.reps[1].start_frame >= len(squat(1)) + 150


def test_us06_a_forward_bend_with_pose_error_does_not_become_a_squat():
    llm = SpyLLM()
    outcome = analyze_set(forward_bend(occluded_hip_error=True), "squat", None, llm, 30, frame_loader=synthetic_image)
    assert outcome.measurements.rep_count == 0
    assert outcome.final_status == "unanalyzable"
    assert llm.calls == 0


def test_us06_incomplete_final_squat_is_not_counted():
    frames = make_frames(SetSpec(reps=[RepSpec(), RepSpec()], trailing_partial=True))
    assert measure_set(frames, "squat", 30).rep_count == 2


def test_us06_repeated_descents_without_clear_standing_are_not_merged_into_one_confident_rep():
    original = squat(2)
    # Both bottoms remain, but the top between them never fully returns to standing.
    frames = join(original[:44], original[70:])
    llm = SpyLLM()
    outcome = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)
    assert outcome.final_status == "unanalyzable"
    assert not outcome.measurements.segmentation_reliable
    assert llm.calls == 0


def test_us06_long_tracking_gap_through_a_rep_does_not_generate_coaching():
    frames = squat(1)
    for i in range(20, 41):
        frames[i] = replace(frames[i], landmarks=None)
    llm = SpyLLM()
    result = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)
    assert result.final_status == "unanalyzable"
    assert llm.calls == 0
    assert result.unanalyzable_reason


def test_us06_tracking_lost_at_end_cannot_silently_hide_the_last_rep():
    frames = squat(2)
    for i in range(75, len(frames)):
        frames[i].landmarks = None
    llm = SpyLLM()
    outcome = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)
    assert outcome.final_status == "unanalyzable"
    assert llm.calls == 0


def test_us06_sudden_camera_scale_change_during_a_rep_is_rejected():
    frames = squat(2)
    for i in range(24, len(frames)):
        frames[i] = replace(frames[i], landmarks={name: replace(point, x=0.5+(point.x-0.5)*0.5,
                              y=0.5+(point.y-0.5)*0.5) for name, point in frames[i].landmarks.items()})
    llm = SpyLLM()
    result = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)
    assert result.final_status == "unanalyzable"
    assert llm.calls == 0


def test_us06_low_confidence_coordinates_do_not_pollute_the_height_signal():
    frames = squat(1)
    baseline = height_signal(frames, "squat").copy()
    for f in frames:
        f.landmarks["right_hip"] = replace(f.landmarks["right_hip"], y=0.99, confidence=0.01)
    signal = height_signal(frames, "squat")
    assert np.max(np.abs(signal - baseline)) < 0.01


def test_us06_low_confidence_knees_do_not_create_angle_measurements():
    frames = make_frames(SetSpec(reps=[RepSpec(), RepSpec()], low_confidence={"knees": 1}))
    m = measure_set(frames, "squat", 30)
    assert all(rep.metrics["knee_angle_min_deg"] is None for rep in m.reps)


def test_us06_validator_rejects_a_self_consistent_reply_when_segmentation_is_unreliable():
    m = measure_set(squat(1), "squat", 30)
    m.segmentation_reliable = False
    m.segmentation_notes = ["Tracking was lost during the movement"]
    ctx = build_validation_context(m, [], {}, None)
    result = validate(coach_output(ctx, m, top=None), ctx)
    assert not result.ok
    assert "unreliable_measurements" in {issue.code for issue in result.issues}


def test_us06_missing_landmark_keys_and_nonfinite_points_cannot_fabricate_metrics():
    frames = squat(2)
    for f in frames:
        del f.landmarks["right_hip"]
        f.landmarks["left_knee"] = replace(f.landmarks["left_knee"], x=float("nan"))
    outcome = analyze_set(frames, "squat", None, SpyLLM(), 30, frame_loader=synthetic_image)
    assert outcome.final_status == "unanalyzable"
    assert all(r.metrics["knee_angle_min_deg"] is None for r in outcome.measurements.reps)


def test_us06_bend_frames_cannot_supply_squat_form_feedback_or_annotation():
    frames = red_team_hypothesis()
    outcome = analyze_set(frames, "squat", None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)
    assert outcome.final_status in ("passed_first_try", "passed_after_retry")
    assert outcome.measurements.rep_count == 2
    cutoff = len(make_frames(SetSpec(reps=[RepSpec(depth_deg=45), RepSpec(depth_deg=45)])))
    assert all(i < cutoff for i in outcome.key_frame_indices)
    assert outcome.annotation is None or outcome.annotation.frame_index < cutoff


@pytest.mark.parametrize("broken", ["overlap", "turn", "evidence", "time", "time_overlap", "metric"])
def test_us06_validator_independently_checks_interval_and_evidence_consistency(broken):
    m = measure_set(squat(2), "squat", 30)
    if broken == "overlap":
        m.reps[1].start_frame = m.reps[0].start_frame
    elif broken == "turn":
        m.reps[0].turn_frame = m.reps[0].end_frame + 1
    elif broken == "evidence":
        m.reps[0].worst_frames["depth_margin"] = m.reps[0].end_frame + 1
    elif broken == "time_overlap":
        m.reps[1].start_time = m.reps[0].start_time
    elif broken == "metric":
        m.reps[0].metrics["knee_angle_min_deg"] = float("inf")
    else:
        m.reps[0].end_time = float("nan")
    ctx = build_validation_context(m, [], {}, None)
    result = validate(coach_output(ctx, m), ctx)
    assert not result.ok
    assert any(i.code == "unreliable_measurements" for i in result.issues)


@pytest.mark.parametrize("lift", ["deadlift", "bench_press", "overhead_press", "romanian_deadlift"])
def test_us06_other_supported_lifts_keep_their_own_segmentation(lift):
    frames = make_frames(SetSpec(lift=lift, reps=[RepSpec() for _ in range(3)]))
    assert measure_set(frames, lift, 30).rep_count == 3


def test_bench_wrist_reversal_with_a_straight_elbow_is_not_a_rep():
    frames = make_frames(SetSpec(lift="bench_press", reps=[RepSpec() for _ in range(3)]))
    cycle = REST + 2 * MOVE + HOLD
    for frame in frames[cycle - REST:2 * cycle + REST]:
        for side in ("left", "right"):
            shoulder = frame.landmarks[f"{side}_shoulder"]
            wrist = frame.landmarks[f"{side}_wrist"]
            elbow = frame.landmarks[f"{side}_elbow"]
            frame.landmarks[f"{side}_elbow"] = replace(elbow, x=(shoulder.x + wrist.x) / 2, y=(shoulder.y + wrist.y) / 2)

    llm = SpyLLM()
    result = analyze_set(frames, "bench_press", None, llm, 30, frame_loader=synthetic_image)

    assert result.final_status == "fallback"
    assert llm.calls == 0
    assert result.measurements.rep_count == 2
    assert all(not cycle <= rep.turn_frame < 2 * cycle for rep in result.measurements.reps)


def test_side_deadlift_return_does_not_require_the_same_hip_height():
    frames = make_frames(SetSpec(lift="deadlift", reps=[RepSpec() for _ in range(3)]))
    last_lowering = 2 * (REST + 2 * MOVE + HOLD) + REST + MOVE + HOLD
    for i, frame in enumerate(frames[last_lowering:], 1):
        shift = 0.07 * min(i / MOVE, 1)
        for side in ("left", "right"):
            for joint in ("hip", "shoulder"):
                key = f"{side}_{joint}"
                point = frame.landmarks[key]
                frame.landmarks[key] = replace(point, y=point.y - shift)

    result = analyze_set(frames, "deadlift", None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)

    assert result.final_status == "passed_first_try"
    assert result.measurements.rep_count == 3
    assert result.measurements.reps[-1].end_frame >= last_lowering


def test_side_deadlift_without_trunk_rotation_can_use_hip_height():
    frames = make_frames(SetSpec(lift="deadlift", reps=[RepSpec() for _ in range(3)]))
    for frame in frames:
        for side in ("left", "right"):
            hip = frame.landmarks[f"{side}_hip"]
            shoulder = frame.landmarks[f"{side}_shoulder"]
            frame.landmarks[f"{side}_shoulder"] = replace(shoulder, x=hip.x, y=hip.y - 0.3)

    assert measure_set(frames, "deadlift", 30).rep_count == 3


def test_squat_with_cropped_ankles_can_display_a_count_without_form_feedback():
    frames = make_frames(SetSpec(reps=[RepSpec(), RepSpec()], low_confidence={"ankles": 1.0}))
    llm = SpyLLM()

    outcome = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)
    view = build_result_view(outcome, None)

    assert outcome.final_status == "fallback"
    assert view["rep_count"] == 2
    assert view["measurement_quality"]["segmentation_reliable"]
    assert view["fallback_note"]
    assert view["top_fix"] is None
    assert view["rep_breakdown"] is None
    assert not view["measurements"]
    assert llm.calls == 0


def test_angled_squat_can_count_when_projected_shins_prevent_a_standing_baseline():
    frames = make_frames(SetSpec(reps=[RepSpec(), RepSpec()], view="angled"))
    for frame in frames:
        for side in ("left", "right"):
            key = f"{side}_ankle"
            knee = frame.landmarks[f"{side}_knee"]
            frame.landmarks[key] = replace(frame.landmarks[key], x=knee.x + 0.15, y=knee.y + 0.02)
    llm = SpyLLM()

    outcome = analyze_set(frames, "squat", None, llm, 30, frame_loader=synthetic_image)

    assert outcome.measurements.camera_angle == "angled"
    assert outcome.final_status == "fallback"
    assert outcome.measurements.rep_count == 2
    assert llm.calls == 0


def test_cropped_squat_with_tracking_lost_mid_rep_does_not_display_a_partial_set_count():
    frames = make_frames(SetSpec(reps=[RepSpec(), RepSpec()], low_confidence={"ankles": 1.0}))
    cycle = REST + 2 * MOVE + HOLD
    for i in range(cycle + REST + MOVE, len(frames)):
        frames[i] = replace(frames[i], landmarks=None)

    outcome = analyze_set(frames, "squat", None, SpyLLM(), 30, frame_loader=synthetic_image)

    assert outcome.final_status == "unanalyzable"
    assert outcome.unanalyzable_reason == BODY_NOT_VISIBLE


def test_cropped_squat_fallback_does_not_count_hip_hinges_or_steps():
    frames = join(walking(), forward_bend(), forward_bend(), walking())
    for frame in frames:
        for side in ("left", "right"):
            key = f"{side}_ankle"
            frame.landmarks[key] = replace(frame.landmarks[key], confidence=0.1)

    outcome = analyze_set(frames, "squat", None, SpyLLM(), 30, frame_loader=synthetic_image)

    assert outcome.final_status == "unanalyzable"
    assert outcome.unanalyzable_reason in (BODY_NOT_VISIBLE, NO_REPS)
