"""The manual evaluation requires complete, independently reviewed fixtures."""

import json
from dataclasses import replace

import pytest

from app.pipeline import analyze_set
from app.testing.fakes import RuleFollowingLLM, synthetic_image
from app.testing.synthetic import squat
from tests.real_video_regression import INITIAL_FILES, Case, CountCase, load_cases, report, score, score_count, verify_original


def _rows():
    rows = []
    for filename in sorted(INITIAL_FILES):
        main = dict(file=filename, sha256="0" * 64, actual_exercise="squat", selected_exercise="squat",
                    reps=3, expected_faults=[], forbidden_faults=["knee_cave"], expected_status="analyzed", reviewed=True)
        rows.extend([main, dict(main, selected_exercise="bench_press", reps=0, expected_status="unanalyzable")])
    return rows


@pytest.mark.parametrize(("change", "message"), [
    (lambda rows: rows.clear(), "no cases"),
    (lambda rows: rows[0].update(reviewed=False), "unreviewed"),
    (lambda rows: rows[0].pop("expected_faults"), "expected_faults"),
    (lambda rows: rows.pop(1), "wrong exercise"),
    (lambda rows: rows.__delitem__(slice(0, 2)), "required recordings"),
])
def test_evaluation_rejects_missing_or_unreviewed_cases(tmp_path, change, message):
    rows = _rows()
    change(rows)
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_cases(labels)


def test_evaluation_checks_original_bytes(tmp_path):
    path = tmp_path / "test.mov"
    with pytest.raises(ValueError, match="missing video"):
        verify_original(path, "0" * 64)
    path.write_bytes(b"changed recording")
    with pytest.raises(ValueError, match="checksum"):
        verify_original(path, "0" * 64)


def test_primary_repetition_count_must_match_exactly():
    case = Case.model_validate(_rows()[0] | {"reps": 4})
    outcome = analyze_set(squat(3), "squat", None, RuleFollowingLLM(), fps=30, frame_loader=synthetic_image)
    result = score(case, outcome, valid_source=True)
    assert not result["rep_ok"]
    assert "expected 4 reps, got 3" in result["failures"]


def test_rejected_valid_set_is_counted_but_wrong_selection_does_not_boost_rep_accuracy():
    primary, mismatch = (Case.model_validate(row) for row in _rows()[:2])
    rows = [dict(case=1, actual="squat", rep_eligible=True, lift_eligible=True, rep_ok=False, lift_ok=False,
                 failures=["valid set was rejected"]),
            dict(case=2, actual="squat", rep_eligible=False, lift_eligible=True, rep_ok=True, lift_ok=True, failures=[])]
    result = report([primary, mismatch], rows, [], live=False)
    assert result["metrics"]["exact_rep_accuracy"] == 0
    assert result["metrics"]["exercise_accuracy"] == 0.5
    assert not result["passed"]


def test_count_evaluation_accepts_signed_counts_with_other_labels_pending(tmp_path):
    rows = _rows()
    for row in rows[::2]:
        row.update(reviewed_rep_count=3, reviewed=False, expected_status=None, expected_faults=None)
    rows[0]["actual_exercise"] = None
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(rows), encoding="utf-8")

    cases = load_cases(labels, counts_only=True)

    assert len(cases) == len(INITIAL_FILES)
    assert cases[0].reviewed_rep_count == 3
    assert cases[0].actual_exercise is None
    with pytest.raises(ValueError, match="unreviewed"):
        load_cases(labels)


def test_count_evaluation_requires_a_signed_count_for_each_recording(tmp_path):
    rows = _rows()
    for row in rows[::2]:
        row["reviewed_rep_count"] = 3
    del rows[0]["reviewed_rep_count"]
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(rows), encoding="utf-8")

    with pytest.raises(ValueError, match="missing reviewed rep counts"):
        load_cases(labels, counts_only=True)


def test_count_evaluation_marks_a_withheld_matching_count_separately():
    case = CountCase.model_validate(_rows()[0] | {"reviewed_rep_count": 3})
    outcome = analyze_set(squat(3), "squat", None, RuleFollowingLLM(), fps=30, frame_loader=synthetic_image)
    withheld = replace(outcome, final_status="unanalyzable", output=None)

    result = score_count(case, withheld)

    assert result["rep_ok"]
    assert result["measured_reps"] == 3
    assert result["returned_reps"] is None


def test_full_evaluation_checks_returned_count_against_signed_footage_count(tmp_path):
    rows = _rows()
    rows[0]["reviewed_rep_count"] = 4
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(rows), encoding="utf-8")

    with pytest.raises(ValueError, match="reviewed rep count conflicts"):
        load_cases(labels)
