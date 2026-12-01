"""The analysis pipeline: measure -> decide if analyzable -> LLM with validation and correction -> annotate."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np
import cv2

from app.analyzability import BODY_NOT_VISIBLE, LIFT_MISMATCH, NO_REPS, check_analyzable
from app.annotate import AnnotationMeta, draw_annotation, encode_png, measurement_label
from app.correction import CorrectionResult, run_correction_loop
from app.faults import DEFAULT_CATALOG, FaultCatalog
from app.lifts import LIFT_LABELS
from app.llm.client import KeyFrame, LLMClient
from app.llm.prompt import build_llm_request, encode_jpeg, select_key_frames
from app.llm.schema import CoachOutput
from app.measure import SetMeasurements, measure_set
from app.pose import PoseFrame
from app.pose_evidence import trusted_poses, usable_image
from app.rules import NotMeasured, coaching_evidence
from app.validator import build_validation_context, measurement_issues
from app.video import VideoUnreadable

FrameLoader = Callable[[int], np.ndarray]


@dataclass
class AnalysisOutcome:
    final_status: str                       # passed_first_try | passed_after_retry | fallback | unanalyzable
    measurements: SetMeasurements
    unanalyzable_reason: str | None = None
    not_measured: list[NotMeasured] = field(default_factory=list)
    confirmed: dict[str, list[int]] = field(default_factory=dict)
    correction: CorrectionResult | None = None
    output: CoachOutput | None = None
    annotation: AnnotationMeta | None = None
    annotated_png: bytes | None = None
    key_frame_indices: list[int] = field(default_factory=list)
    catalog: FaultCatalog = DEFAULT_CATALOG
    evidence_unreliable: bool = False


def analyze_set(frames: Sequence[PoseFrame], lift: str, note: str | None, llm: LLMClient, fps: float,
                frame_loader: FrameLoader | None = None,
                on_stage: Callable[[str], None] | None = None,
                catalog: FaultCatalog | None = None) -> AnalysisOutcome:
    """`catalog` is the saved fault list when the analysis started (defaults to the Alpha list)."""
    catalog = catalog or DEFAULT_CATALOG
    frames = list(frames)
    m = measure_set(frames, lift, fps)
    reason = check_analyzable(frames, m.rep_count, lift=lift)
    if reason == BODY_NOT_VISIBLE and m.rep_count_only:
        reason = None
    if reason in (None, NO_REPS) and m.analysis_lift != lift:
        reason = f"{LIFT_MISMATCH} Select {LIFT_LABELS[m.analysis_lift]} and try again."
    if not reason and (problems := measurement_issues(m, include_form=False)):
        reason = "We couldn't reliably separate the repetitions. " + " ".join(problems)
    if reason:
        return AnalysisOutcome(final_status="unanalyzable", measurements=m, unanalyzable_reason=reason, catalog=catalog)
    if m.rep_count_only:
        return AnalysisOutcome(final_status="fallback", measurements=m, catalog=catalog)

    def limited(correction=None, not_measured=()):
        return AnalysisOutcome("fallback", m, catalog=catalog, correction=correction,
                               not_measured=list(not_measured), evidence_unreliable=True)

    if measurement_issues(m):
        return limited()
    by_index = {f.index: f for f in frames}
    trusted = trusted_poses(frames)
    not_measured, confirmed, invalid_finding = coaching_evidence(m, by_index, catalog, trusted)
    if (invalid_finding and not confirmed) or not trusted:
        return limited(not_measured=not_measured)
    if len(not_measured) == len(catalog.faults_for(m.analysis_lift)):
        return AnalysisOutcome("fallback", m, not_measured=not_measured, catalog=catalog)
    ctx = build_validation_context(m, not_measured, confirmed, note, catalog, reviewed_coaching=True)
    picks = select_key_frames(m, confirmed, list(trusted), catalog)
    images: dict[int, np.ndarray] = {}

    def read(index):
        if frame_loader is None:
            raise VideoUnreadable("no evidence frame loader")
        image = frame_loader(index)
        if not usable_image(image, by_index[index].source):
            raise VideoUnreadable(f"invalid evidence frame {index}")
        return image

    try:
        images = {i: read(i) for i, _ in picks}
        key_frames = [KeyFrame(i, by_index[i].timestamp, rep, encode_jpeg(images[i])) for i, rep in picks]
    except (VideoUnreadable, OSError, cv2.error, ValueError, KeyError):
        return limited()
    if not key_frames:
        return limited()
    correction = run_correction_loop(llm, build_llm_request(m, not_measured, confirmed, note, key_frames, catalog), ctx,
                                     on_stage=on_stage)

    outcome = AnalysisOutcome(final_status=correction.status, measurements=m, not_measured=not_measured,
                              confirmed=confirmed, correction=correction, output=correction.output,
                              key_frame_indices=[i for i, _ in picks], catalog=catalog)
    out = correction.output
    try:
        support = out.supporting_measurement if out else None
        verified_indices = set(images)
        if support and support.metric != "bar_drift_ratio":
            fault = catalog.get(ctx.lift, out.top_fault_id)
            rep = m.reps[support.rep - 1]
            index = rep.worst_frames[fault.metric]
            value = rep.metrics[fault.metric]
            label = measurement_label(fault, value)
            image = images[index] if index in images else read(index)
            verified_indices.add(index)
            outcome.annotated_png = encode_png(draw_annotation(image, trusted[index], label))
            outcome.annotation = AnnotationMeta(fault.id, rep.rep, index, by_index[index].timestamp,
                                                rep.start_time, fault.metric, value, label)

        # A rule-based fallback still lists confirmed faults in the rep breakdown.
        cited = confirmed.items() if not out else [(fault.fault_id, fault.reps) for fault in out.other_faults]
        if out and out.top_fault_id:
            cited.append((out.top_fault_id, out.fault_reps))
        for fault_id, reps in cited:
            metric = catalog.get(ctx.lift, fault_id).metric
            for number in reps:
                index = m.reps[number - 1].worst_frames[metric]
                if index not in verified_indices:
                    read(index)
                    verified_indices.add(index)
    except (VideoUnreadable, OSError, cv2.error, ValueError, KeyError):
        return limited(correction)
    return outcome
