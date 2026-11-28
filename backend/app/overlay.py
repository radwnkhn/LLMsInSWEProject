"""Compact, time-aligned body landmarks for drawing a skeleton over the stored video."""
from __future__ import annotations

import math
from typing import Sequence

from app.annotate import SKELETON
from app.pose import PoseFrame
from app.pose_evidence import trusted_poses

OVERLAY_FPS = 10
MAX_OVERLAY_FRAMES = 601  # Uploads are limited to 60 seconds.
JOINT_NAMES = sorted({name for connection in SKELETON for name in connection})
CONNECTIONS = [[JOINT_NAMES.index(a), JOINT_NAMES.index(b)] for a, b in SKELETON]


def build_pose_overlay(frames: Sequence[PoseFrame]) -> dict | None:
    trusted = trusted_poses(frames)
    sizes = {(f.source.width, f.source.height) for f in frames if f.source is not None}
    if len(sizes) > 1:
        return None
    samples = []
    last_slot = -1
    visible = False
    for frame in frames:
        if not math.isfinite(frame.timestamp) or not 0 <= frame.timestamp <= 60:
            continue
        slot = int((frame.timestamp + 0.000001) * OVERLAY_FPS)
        if slot <= last_slot:
            continue
        last_slot = slot
        points = []
        landmarks = trusted.get(frame.index, {})
        for name in JOINT_NAMES:
            point = landmarks.get(name)
            if point:
                points.append([round(point.x, 4), round(point.y, 4), round(point.confidence, 3)])
                visible = True
            else:
                points.append(None)
        samples.append({"time": round(frame.timestamp, 4), "points": points})
        if len(samples) >= MAX_OVERLAY_FRAMES:
            break
    if not visible:
        return None
    result = {"joint_names": JOINT_NAMES, "connections": CONNECTIONS, "frames": samples}
    if sizes:
        result["frame_size"] = list(sizes.pop())
    return result
