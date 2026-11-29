import json
from dataclasses import replace

import numpy as np
import pytest

from app.annotate import draw_annotation
from app.pipeline import analyze_set
from app.results import build_result_view
from app.testing.fakes import RuleFollowingLLM, ScriptedLLM, synthetic_image
from app.testing.synthetic import RepSpec, SetSpec, make_frames, squat
from app.validator import validate
from tests.helpers import coach_output, context_for


@pytest.mark.parametrize("lift,reps,rule", [
    ("deadlift", [RepSpec(rounding=35)] * 3, "rounded_back"),
    ("deadlift", [RepSpec(lockout_lean=30)] * 3, "incomplete_lockout"),
    ("romanian_deadlift", [RepSpec(rounding=35)] * 3, "rounded_back"),
    ("bench_press", [RepSpec(bar_drift=0.25)] * 3, "bar_path_drift"),
])
def test_coaching_withholds_claims_the_projection_cannot_measure(lift, reps, rule):
    outcome = analyze_set(make_frames(SetSpec(lift=lift, reps=reps)), lift, None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)
    assert rule in {check.check for check in outcome.not_measured}
    assert rule not in outcome.confirmed
    assert not outcome.annotation or outcome.annotation.fault_id != rule


def test_an_existing_rep_number_does_not_support_a_claim_about_the_wrong_rep():
    frames = squat(5, torso_bump={4: 25, 5: 25})
    ctx, m = context_for(frames)
    out = coach_output(ctx, m, top="hips_rise_early", reps=[4, 5],
                       explanation="On rep 2 your hips shot up before your chest.")
    assert any(i.code == "unsupported_rep_reference" for i in validate(out, ctx).issues)


def test_nonfinite_supporting_value_never_passes():
    ctx, m = context_for(squat(5, torso_bump={4: 25, 5: 25}))
    out = coach_output(ctx, m, top="hips_rise_early", reps=[4, 5])
    out["supporting_measurement"]["value"] = float("nan")
    assert not validate(out, ctx).ok


@pytest.mark.parametrize(("change", "problem"), [
    ({"cue": "Tuck elbows to forty five degrees"}, "unreviewed_cue"),
    ({"explanation": "Your hips tipped by 22 degrees and your knees are at risk."}, "unreviewed_explanation"),
    ({"explanation": "No supported faults were identified."}, "contradictory_feedback"),
])
def test_unreviewed_or_contradictory_prose_retries_before_it_can_be_displayed(change, problem):
    frames = squat(5, torso_bump={4: 25, 5: 25})
    mock = RuleFollowingLLM()
    analyze_set(frames, "squat", None, mock, 30, frame_loader=synthetic_image)
    good = mock.reply_for(mock.requests[0])
    bad = json.dumps(json.loads(good) | change)
    outcome = analyze_set(frames, "squat", None, ScriptedLLM([bad, good]), 30, frame_loader=synthetic_image)
    assert outcome.final_status == "passed_after_retry"
    assert problem in {i.code for i in outcome.correction.attempts[0].issues}
    view = build_result_view(outcome, None)
    assert view["top_fix"]["observation"]
    assert 1 <= len(view["top_fix"]["corrections"]) <= 2


def test_projected_metric_without_its_evidence_frame_is_not_a_citable_fault(monkeypatch):
    from app import pipeline

    measure = pipeline.measure_set

    def missing_evidence(*args):
        m = measure(*args)
        for rep in m.reps:
            rep.worst_frames.pop("torso_lean_increase_deg", None)
        return m

    monkeypatch.setattr(pipeline, "measure_set", missing_evidence)
    outcome = analyze_set(squat(5, torso_bump={4: 25, 5: 25}), "squat", None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)
    assert "hips_rise_early" not in outcome.confirmed
    assert not outcome.annotation or outcome.annotation.fault_id != "hips_rise_early"
    assert any(c.check == "hips_rise_early" for c in outcome.not_measured)


def test_annotation_accepts_missing_and_nonfinite_landmarks():
    landmarks = squat(1)[12].landmarks.copy()
    landmarks.pop("left_ankle")
    landmarks["right_wrist"] = replace(landmarks["right_wrist"], x=float("nan"))
    assert draw_annotation(np.zeros((80, 80, 3), dtype=np.uint8), landmarks, "Estimate").shape == (80, 80, 3)


def test_bench_lockout_needs_evidence_from_the_return_to_the_top(monkeypatch):
    from app import pipeline

    original = pipeline.measure_set

    def early_evidence(*args):
        result = original(*args)
        for rep in result.reps:
            rep.metrics["lockout_elbow_angle_deg"] = 145.0
            rep.worst_frames["lockout_elbow_angle_deg"] = rep.start_frame
        return result

    monkeypatch.setattr(pipeline, "measure_set", early_evidence)
    frames = make_frames(SetSpec(lift="bench_press", reps=[RepSpec()] * 3))
    outcome = analyze_set(frames, "bench_press", None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)
    assert "incomplete_lockout" not in outcome.confirmed
    assert any(c.check == "incomplete_lockout" for c in outcome.not_measured)
    assert outcome.annotation is None


def test_horizontal_range_does_not_publish_a_single_frame_as_trajectory_evidence():
    frames = make_frames(SetSpec(reps=[RepSpec(bar_drift=0.3)] * 3))
    outcome = analyze_set(frames, "squat", None, RuleFollowingLLM(), 30, frame_loader=synthetic_image)
    assert outcome.output.top_fault_id == "bar_path_drift"
    assert outcome.annotation is None


@pytest.mark.parametrize("fallback", [False, True])
def test_rep_breakdown_uses_the_supported_movement_title(fallback):
    frames = make_frames(SetSpec(reps=[RepSpec(bar_drift=0.3)] * 3))
    coach = ScriptedLLM(["invalid reply"]) if fallback else RuleFollowingLLM()
    outcome = analyze_set(frames, "squat", None, coach, 30, frame_loader=synthetic_image)
    result = build_result_view(outcome, None)
    assert outcome.confirmed["bar_path_drift"] == [1, 2, 3]
    assert all("Shoulder position shifts during the squat" in row["faults"]
               for row in result["rep_breakdown"]["rows"])
    assert all("Bar drifts forward and back" not in row["faults"] for row in result["rep_breakdown"]["rows"])


def test_coaching_request_uses_the_projected_movement_title():
    frames = make_frames(SetSpec(reps=[RepSpec(bar_drift=0.3)] * 3))
    coach = RuleFollowingLLM()
    analyze_set(frames, "squat", None, coach, 30, frame_loader=synthetic_image)
    fault = next(item for item in coach.requests[0].payload["fault_list"] if item["id"] == "bar_path_drift")
    assert fault["name"] == "Shoulder position shifts during the squat"


def test_depth_observation_respects_the_saved_target():
    from app.faults import FaultCatalog, edit_fault, get_fault

    catalog = FaultCatalog([edit_fault(get_fault("squat", "insufficient_depth"), threshold=0.8)])
    outcome = analyze_set(squat(3), "squat", None, RuleFollowingLLM(), 30, catalog=catalog, frame_loader=synthetic_image)
    result = build_result_view(outcome, None)
    assert result["top_fix"]["evidence"]["value"] > 0
    assert "saved depth target" in result["top_fix"]["observation"]
