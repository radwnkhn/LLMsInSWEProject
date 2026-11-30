"""Decides whether a video can be analyzed at all, before any AI is involved."""
from __future__ import annotations

from typing import Sequence

from app.measure import CONFIDENCE_THRESHOLD, KEY_GROUPS, group_confidence
from app.pose import PoseFrame

NO_PERSON = "Couldn't analyze: no person found"
BODY_NOT_VISIBLE = "Couldn't analyze: body not clearly visible"
NO_REPS = "Couldn't analyze: no reps found"
LIFT_MISMATCH = "The video doesn't match the selected exercise."

# Standing arm exercises can be filmed from the hips up.
STANDING_ARM_GROUPS = ("hips", "shoulders", "elbows", "wrists")


def check_analyzable(frames: Sequence[PoseFrame], rep_count: int, *, lift: str | None = None) -> str | None:
    """Returns the reason the video can't be analyzed, or None if it can."""
    if not any(f.landmarks for f in frames):
        return NO_PERSON
    groups = STANDING_ARM_GROUPS if lift in ("bicep_curl", "lateral_raise") else KEY_GROUPS
    unclear = sum(
        1 for f in frames
        if not f.landmarks or any(group_confidence(f, g) < CONFIDENCE_THRESHOLD for g in groups)
    )
    if unclear > len(frames) / 2:
        return BODY_NOT_VISIBLE
    if rep_count == 0:
        return NO_REPS
    return None
