"""Measurements for strict standing curls, floor push-ups and standing lateral raises."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Sequence

from app.faults import FAULTS
from app.measure import (
    Point, RepMeasurement, SetMeasurements, classify_camera_angle, count_reps,
    joint_angle, low_confidence_groups, torso_lean_deg,
)
from app.pose import PoseFrame
from app.pose_evidence import trusted_poses
from app.segmentation import MAX_TRACKING_GAP

SIDES = ("left", "right")
JOINTS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
TORSO_ARM_BONES = ((0, 1), (0, 3))
FOREARM = (1, 2)
LEG_BONES = ((3, 4), (4, 5))
COUNTING_BONES = {
    "bicep_curl": (*TORSO_ARM_BONES, FOREARM),
    "push_up": (*TORSO_ARM_BONES, FOREARM, *LEG_BONES),
    "lateral_raise": TORSO_ARM_BONES,
}
PUSH_UP_START_LOOKBACK = 0.35  # Seconds before a smoothed descent candidate.


@dataclass(frozen=True)
class Sample:
    motion: float
    confidence: float
    # Auxiliary motion verifies that an elbow cycle also moved the wrist or shoulder.
    travel: float
    form: float | None


@dataclass(frozen=True)
class CycleLimits:
    min_swing: float
    rest_max: float
    turn_min: float
    min_travel: float


def _standing(shoulder, hip, knee, ankle, *, max_lean, min_knee_angle):
    if torso_lean_deg(shoulder, hip) > max_lean:
        return False
    return knee is None or ankle is None or (
        math.dist(hip, knee) > 0.01 and math.dist(knee, ankle) > 0.01
        and joint_angle(hip, knee, ankle) >= min_knee_angle
    )


def _curl(points, confidence):
    shoulder, elbow, wrist, hip, knee, ankle = points
    if not _standing(shoulder, hip, knee, ankle, max_lean=35, min_knee_angle=148):
        return None
    torso = math.dist(shoulder, hip)
    return Sample(180 - joint_angle(shoulder, elbow, wrist), confidence,
                  (shoulder[1] - wrist[1]) / torso, joint_angle(hip, shoulder, elbow))


def _push_up(points, confidence):
    shoulder, elbow, wrist, hip, knee, ankle = points
    torso = math.dist(shoulder, hip)
    if (torso_lean_deg(shoulder, ankle) < 58
            or (shoulder[0] - hip[0]) * (hip[0] - ankle[0]) <= 0
            or abs(wrist[1] - ankle[1]) > 0.4 * torso
            or wrist[1] - shoulder[1] < 0.05 * torso
            or joint_angle(hip, knee, ankle) < 140):
        return None
    return Sample(180 - joint_angle(shoulder, elbow, wrist), confidence,
                  (shoulder[1] - wrist[1]) / torso, 180 - joint_angle(shoulder, hip, ankle))


def _raise(left, right, confidence):
    elevation = []
    elbows = []
    outward = []
    shoulder_center = (left[0][0] + right[0][0]) / 2
    for shoulder, elbow, wrist, hip, knee, ankle in (left, right):
        if not _standing(shoulder, hip, knee, ankle, max_lean=30, min_knee_angle=145):
            return None
        # Both arms must move away from the shoulder midpoint in the image.
        direction = 1 if shoulder[0] > shoulder_center else -1
        outward.append(direction * (elbow[0] - shoulder[0]) / math.dist(shoulder, hip))
        elevation.append(joint_angle((shoulder[0], shoulder[1] + 1), shoulder, elbow))
        if wrist is not None and math.dist(elbow, wrist) > 0.01:
            elbows.append(joint_angle(shoulder, elbow, wrist))
    return Sample(min(elevation), confidence, min(outward), min(elbows) if len(elbows) == 2 else None)


def _aspect(frame: PoseFrame) -> float:
    return frame.source.width / frame.source.height if frame.source else 1.0


def _camera_view(frames):
    # The existing classifier compares lengths. Put x and y in the same units first.
    scaled = []
    for frame in frames:
        aspect = _aspect(frame)
        if aspect != 1 and frame.landmarks:
            frame = replace(frame, landmarks={name: replace(mark, x=mark.x * aspect)
                                              for name, mark in frame.landmarks.items()})
        scaled.append(frame)
    return classify_camera_angle(scaled)


def _samples(frames, lift):
    trusted = trusted_poses(frames)
    bones = COUNTING_BONES[lift]
    required = {index for bone in bones for index in bone}
    by_side = {side: [] for side in SIDES}
    for frame in frames:
        points = trusted.get(frame.index, {})
        aspect = _aspect(frame)
        sides: dict[str, tuple[tuple[Point | None, ...], float]] = {}
        for side in SIDES:
            landmarks = [points.get(f"{side}_{joint}") for joint in JOINTS]
            if any(landmarks[index] is None for index in required):
                continue
            coordinates = tuple((mark.x * aspect, mark.y) if mark is not None else None for mark in landmarks)
            if all(math.dist(coordinates[a], coordinates[b]) > 0.01 for a, b in bones):
                sides[side] = coordinates, min(landmarks[index].confidence for index in required)
        if lift == "lateral_raise":
            candidate = None
            if len(sides) == 2:
                left, right = (sides[side] for side in SIDES)
                candidate = _raise(left[0], right[0], min(left[1], right[1]))
            by_side["left"].append(candidate)
        else:
            sample = _curl if lift == "bicep_curl" else _push_up
            for side in SIDES:
                by_side[side].append(sample(*sides[side]) if side in sides else None)
    # Use one arm for the entire clip so a change of tracked side cannot create a repetition.
    return max(by_side.values(), key=lambda samples: (
        sum(s is not None for s in samples), sum(s.confidence for s in samples if s is not None)
    ))


def _observed_runs(frames, samples):
    start = previous = None
    for i, sample in enumerate(samples):
        if sample is None:
            continue
        if previous is not None:
            # Discard floating-point roundoff when subtracting video timestamps.
            gap = round(frames[i].timestamp - frames[previous].timestamp, 9)
            if not 0 < gap <= MAX_TRACKING_GAP:
                yield start, previous + 1
                start = None
        if start is None:
            start = i
        previous = i
    if previous is not None:
        yield start, previous + 1


# Motion is elbow flexion for curls and push-ups, and upper-arm elevation for lateral raises.
# Counting limits are deliberately broader than the coaching targets.
LIMITS = {
    "bicep_curl": CycleLimits(min_swing=35, rest_max=62, turn_min=70, min_travel=0.19),
    "push_up": CycleLimits(min_swing=28, rest_max=43, turn_min=42, min_travel=0.075),
    "lateral_raise": CycleLimits(min_swing=30, rest_max=28, turn_min=48, min_travel=0.22),
}


def _reps_in_run(frames, samples, lift, first, stop):
    limits = LIMITS[lift]
    signal = [sample.motion if sample is not None else math.nan for sample in samples[first:stop]]
    candidates = count_reps(signal, rest="low", min_amplitude=limits.min_swing)
    faults = FAULTS[lift]
    previous_end = first
    for candidate in candidates:
        center = first + candidate.turn
        proposed_start = first + candidate.start
        observed = [i for i in range(proposed_start, first + candidate.end + 1) if samples[i] is not None]
        if not observed:
            continue
        start, end = observed[0], observed[-1]
        if lift == "push_up" and samples[start].motion > limits.rest_max:
            # Smoothing can place the start after a fast descent has begun. Use
            # a nearby observed high plank within the same tracked run.
            cutoff = frames[proposed_start].timestamp - PUSH_UP_START_LOOKBACK
            start = next(
                (i for i in range(proposed_start - 1, previous_end - 1, -1)
                 if frames[i].timestamp >= cutoff
                 and samples[i] is not None and samples[i].motion <= limits.rest_max),
                start,
            )
            observed = [i for i in range(start, end + 1) if samples[i] is not None]
        turn = min(observed, key=lambda i: abs(frames[i].timestamp - frames[center].timestamp))
        if not (frames[turn].timestamp - frames[start].timestamp >= 0.18
                and frames[end].timestamp - frames[turn].timestamp >= 0.18):
            continue
        a, b, c = (samples[i] for i in (start, turn, end))
        rest = max(a.motion, c.motion)
        if rest > limits.rest_max or b.motion < limits.turn_min or b.motion - rest < limits.min_swing:
            continue
        travel = b.travel
        if lift == "lateral_raise":
            # Arms can reach their widest point before they reach maximum elevation.
            travel = max(samples[i].travel for i in observed)
        if travel - max(a.travel, c.travel) < limits.min_travel:
            continue
        # Short gaps may support a count from the surrounding pose. They cannot
        # establish the turning-point measurements needed for feedback.
        observed_turn = all(samples[i] is not None for i in range(center - 1, center + 2))
        if lift == "bicep_curl":
            peak = max(observed, key=lambda i: samples[i].form)
            checks = ((max(0., samples[peak].form - a.form) if observed_turn else None, peak), (180 - c.motion, end))
        elif lift == "push_up":
            peak = max(observed, key=lambda i: samples[i].form)
            checks = ((180 - b.motion if observed_turn else None, turn), (samples[peak].form, peak))
        else:
            checks = ((b.motion if observed_turn else None, turn), (b.form if observed_turn else None, turn))
        previous_end = end
        # Keep precise timestamps: shared evidence checks bound each cited frame by these times.
        yield RepMeasurement(
            0, frames[start].index, frames[turn].index, frames[end].index,
            frames[start].timestamp, frames[end].timestamp,
            metrics={fault.metric: round(value, 2) if value is not None else None
                     for fault, (value, _) in zip(faults, checks)},
            worst_frames={fault.metric: frames[i].index for fault, (value, i) in zip(faults, checks) if value is not None},
        )


def measure_upper_body(frames: Sequence[PoseFrame], lift: str, fps: float) -> SetMeasurements:
    """Measure rest–effort–rest cycles for the selected exercise."""
    camera = _camera_view(frames)
    expected_view = "front" if lift == "lateral_raise" else "side"
    m = SetMeasurements(lift, None, camera, fps, [], low_confidence_groups(frames), len(frames),
                        thigh_length=None, holds_bar=False)
    if camera != expected_view:
        framing = "your whole body" if lift == "push_up" else "your hips and arms"
        m.segmentation_notes.append(f"Film from the {expected_view} with {framing} visible.")
        return m
    samples = _samples(frames, lift)
    if lift == "lateral_raise":
        observed = [sample for sample in samples if sample is not None]
        if 2 * sum(sample.form is not None for sample in observed) <= len(observed):
            m.segmentation_notes.append("Keep both wrists visible throughout the set.")
            return m
    turn_min = LIMITS[lift].turn_min
    active_runs = [(first, stop) for first, stop in _observed_runs(frames, samples)
                   if any(sample is not None and sample.motion >= turn_min for sample in samples[first:stop])]
    if len(active_runs) > 1:
        m.segmentation_reliable = False
        m.segmentation_notes.append("Tracking was interrupted between repetitions.")
    elif active_runs:
        first, stop = active_runs[0]
        for number, rep in enumerate(_reps_in_run(frames, samples, lift, first, stop), 1):
            rep.rep = number
            m.reps.append(rep)
    return m
