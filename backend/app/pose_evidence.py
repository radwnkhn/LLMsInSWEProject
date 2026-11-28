"""Checks for images and landmarks that can be shown as coaching evidence."""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from app.measure import CONFIDENCE_THRESHOLD
from app.pose import FrameReference, Landmark, PoseFrame

POSE_EVIDENCE_NOTE = "Pose tracking was unreliable or the matching video frame was unavailable. Only the rep count is shown."
SIDES = ("left", "right")
LIMBS = (("shoulder", "elbow"), ("elbow", "wrist"), ("hip", "knee"), ("knee", "ankle"))


def usable_image(image: np.ndarray, source: FrameReference | None) -> bool:
    if (not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3
            or image.dtype != np.uint8 or min(image.shape[:2]) < 2):
        return False
    # Reject blank/solid placeholders. A dark scene with actual detail remains eligible.
    sample = image[::max(1, image.shape[0] // 72), ::max(1, image.shape[1] // 72)]
    if not np.any(np.ptp(sample, axis=(0, 1))) and not np.any(np.ptp(image, axis=(0, 1))):
        return False
    return source is None or FrameReference.from_image(image) == source


def _distance(a: Landmark, b: Landmark, aspect: float) -> float:
    return math.hypot((a.x - b.x) * aspect, a.y - b.y)


def _spatial_points(frame: PoseFrame) -> tuple[dict[str, Landmark], float, float]:
    points = {name: point for name, point in (frame.landmarks or {}).items()
              if 0 <= point.x <= 1 and 0 <= point.y <= 1 and CONFIDENCE_THRESHOLD <= point.confidence <= 1
              and (frame.foreground_joints is None or name in frame.foreground_joints)}
    aspect = frame.source.width / frame.source.height if frame.source else 1.0
    sizes = [_distance(points[f"{side}_shoulder"], points[f"{side}_hip"], aspect)
             for side in SIDES if f"{side}_shoulder" in points and f"{side}_hip" in points]
    torso = max(sizes, default=0)
    if torso < 0.015:
        return {}, torso, aspect
    for side in SIDES:
        for near, far in LIMBS:
            a, b = f"{side}_{near}", f"{side}_{far}"
            if a in points and b in points and _distance(points[a], points[b], aspect) > 2.4 * torso:
                del points[b]
    return points, torso, aspect


def trusted_poses(frames: Sequence[PoseFrame]) -> dict[int, dict[str, Landmark]]:
    """Remove off-body joints and isolated jumps before drawing or citing a frame."""
    spatial = [_spatial_points(frame) for frame in frames]
    trusted = {}
    for i, frame in enumerate(frames):
        points, torso, aspect = spatial[i]
        if (0 < i < len(frames) - 1 and 0 < frame.timestamp - frames[i - 1].timestamp <= 0.15
                and 0 < frames[i + 1].timestamp - frame.timestamp <= 0.15):
            before, before_torso, _ = spatial[i - 1]
            after, after_torso, _ = spatial[i + 1]
            reference_torso = max(before_torso, after_torso) or torso
            points = {name: point for name, point in points.items()
                      if name not in before or name not in after
                      or min(_distance(point, before[name], aspect), _distance(point, after[name], aspect)) <= 0.7 * reference_torso
                      or _distance(before[name], after[name], aspect) > 0.35 * reference_torso}
        if any(f"{side}_shoulder" in points and f"{side}_hip" in points for side in SIDES):
            trusted[frame.index] = points
    return trusted
