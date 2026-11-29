"""Safety failures exercised before the production path is changed."""

from dataclasses import replace

from app.measure import detect_lift, measure_set
from app.testing.fakes import synthetic_image
from app.pipeline import analyze_set
from app.testing.synthetic import RepSpec, SetSpec, make_frames, squat, standing_still
from app.validator import validate
from tests.helpers import coach_output, context_for


def test_bench_selected_as_squat_is_rejected_before_coaching():
    class UnexpectedCoach:
        def complete(self, request):
            raise AssertionError("mismatch must never reach coaching")

    frames = make_frames(SetSpec(lift="bench_press", reps=[RepSpec() for _ in range(3)]))
    outcome = analyze_set(frames, "squat", None, UnexpectedCoach(), fps=30, frame_loader=synthetic_image)
    assert outcome.final_status == "unanalyzable"
    assert "selected exercise" in outcome.unanalyzable_reason
    assert outcome.correction is None


def with_hidden_tail_joint(frames, joint):
    last = frames[-1]
    landmarks = {name: replace(point, confidence=0.0) if name.endswith(f"_{joint}") else point
                 for name, point in last.landmarks.items()}
    tail = replace(last, index=last.index + 1, timestamp=last.timestamp + 1 / 30, landmarks=landmarks)
    return [*frames, tail]


def test_bench_classification_survives_a_tail_frame_with_hidden_hips():
    frames = make_frames(SetSpec(lift="bench_press", reps=[RepSpec() for _ in range(3)]))
    assert detect_lift(with_hidden_tail_joint(frames, "hip")) == "bench_press"


def test_standing_classification_survives_a_tail_frame_with_hidden_wrists():
    assert detect_lift(with_hidden_tail_joint(squat(3), "wrist")) == "squat"


def test_deadlift_setup_with_horizontal_torso_is_not_a_bench_press():
    setup = standing_still(n=180, lift="deadlift")
    setup = [replace(frame, landmarks={
        name: replace(point, y=frame.landmarks[name.replace("shoulder", "hip")].y)
        if name.endswith("_shoulder") else point for name, point in frame.landmarks.items()
    }) for frame in setup]
    reps = make_frames(SetSpec(lift="deadlift", reps=[RepSpec() for _ in range(2)]))
    assert detect_lift([*setup, *reps]) == "deadlift"


def test_standing_after_bench_set_does_not_raise_rep_threshold():
    bench = make_frames(SetSpec(lift="bench_press", reps=[RepSpec() for _ in range(4)]))
    tail = [replace(frame, index=len(bench) + frame.index, timestamp=len(bench) / 30 + frame.timestamp, landmarks={
        name: replace(point, y=frame.landmarks[name.replace("wrist", "shoulder")].y + 0.45)
        if name.endswith("_wrist") else point for name, point in frame.landmarks.items()
    }) for frame in standing_still(n=60)]
    assert measure_set([*bench, *tail], "bench_press", fps=30).rep_count == 4


def test_validator_rejects_unassessable_fault_hidden_in_explanation():
    ctx, measurements = context_for(squat(3))
    reply = coach_output(ctx, measurements)
    reply["explanation"] = "I saw knee cave at the bottom."
    assert any(issue.code == "unsupported_text_fault" for issue in validate(reply, ctx).issues)


def test_validator_rejects_absent_fault_hidden_in_explanation():
    ctx, measurements = context_for(squat(3, view="front"))
    reply = coach_output(ctx, measurements)
    reply["explanation"] = "Your knees caved inward on rep 1."
    assert any(issue.code == "unsupported_text_fault" for issue in validate(reply, ctx).issues)


def test_validator_allows_an_explanation_of_limited_visibility():
    ctx, measurements = context_for(squat(3))
    reply = coach_output(ctx, measurements)
    reply["explanation"] = "I couldn't assess knee cave from the side view."
    assert validate(reply, ctx).ok
