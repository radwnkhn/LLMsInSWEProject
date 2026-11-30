import json

import pytest

from app.lifts import ORIGINAL_LIFTS
from tests.coaching_audit import load_held_out_cases


@pytest.fixture
def labels(tmp_path):
    rows = [{"file": f"{lift}-{i}.mov", "sha256": f"{index * 2 + i + 1:064x}", "actual_exercise": lift,
             "selected_exercise": lift, "reviewed_rep_count": 4, "reviewed": True}
            for index, lift in enumerate(ORIGINAL_LIFTS) for i in range(2)]
    return tmp_path / "labels.json", rows


def test_held_out_audit_accepts_two_reviewed_new_recordings_per_lift(labels):
    manifest, rows = labels
    manifest.write_text(json.dumps(rows), encoding="utf-8")
    cases = load_held_out_cases(manifest, original_hashes={"f" * 64})
    assert [case.file for case in cases] == [row["file"] for row in rows]


@pytest.mark.parametrize("problem", ["unreviewed", "missing_count", "wrong_exercise", "repeated_exercise",
                                      "duplicate_video", "known_video"])
def test_held_out_audit_rejects_unreviewed_or_overlapping_inputs(labels, problem):
    manifest, rows = labels
    if problem == "unreviewed":
        rows[0]["reviewed"] = False
    elif problem == "missing_count":
        del rows[0]["reviewed_rep_count"]
    elif problem == "wrong_exercise":
        rows[0]["selected_exercise"] = rows[-1]["actual_exercise"]
    elif problem == "repeated_exercise":
        rows[0]["actual_exercise"] = rows[0]["selected_exercise"] = rows[-1]["actual_exercise"]
    elif problem == "duplicate_video":
        rows[0]["sha256"] = rows[-1]["sha256"]
    elif problem == "known_video":
        rows[0]["sha256"] = "f" * 64
    manifest.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError):
        load_held_out_cases(manifest, original_hashes={"f" * 64})
