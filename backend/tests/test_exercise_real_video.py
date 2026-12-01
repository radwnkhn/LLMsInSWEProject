"""Opt-in real MediaPipe regression through /uploads using the licensed samples in the release report."""
import os
from pathlib import Path

import pytest

from app.faults import METRICS
from tests.exercise_preview_video import evaluate
from tests.real_video_regression import DEFAULT_MODEL

FOOTAGE_DIR = os.getenv("ALIBI_EXERCISE_VIDEO_DIR")
pytestmark = pytest.mark.skipif(not FOOTAGE_DIR, reason="set ALIBI_EXERCISE_VIDEO_DIR for licensed footage tests")


@pytest.mark.parametrize(("name", "lift", "trim", "expected_reps"), [
    ("subject_004_bicep_curl_good_side.mp4", "bicep_curl", (1, 18.5), 2),
    ("subject_001_bicep_curl_good_front.mp4", "bicep_curl", (1, 9), None),
    ("pexels-pushup-gym.mp4", "push_up", None, 4),
    ("subject_001_push_up_bad_side.mp4", "push_up", (3, 8), 3),
    ("ymove-raise.mp4", "lateral_raise", (0.1, 6.5), None),
    ("pexels-raise.mp4", "lateral_raise", (0.1, 6.5), None),
])
def test_licensed_exercise_footage(name, lift, trim, expected_reps):
    model = Path(os.environ.get("POSE_MODEL_PATH") or DEFAULT_MODEL)
    result = evaluate(Path(FOOTAGE_DIR) / name, lift, model, trim)
    assert result["returned_reps"] == expected_reps
    if expected_reps is None:
        assert result["status"] == "unanalyzable"
        assert not result["cited_faults"] and result["annotation"] is None
    else:
        assert result["status"] == "passed_first_try"
        assert set(result["measurements"][0]["metrics"]) == set(METRICS[lift])
        if name == "subject_001_push_up_bad_side.mp4":
            assert result["cited_faults"]["push_up_hips_out_of_line"] == [1]
            assert result["annotation"] is not None
        else:
            assert not result["cited_faults"]
