"""What the results screen shows, built only from measurements and validated output."""
from __future__ import annotations

import math

from app.breakdown import build_rep_breakdown
from app.coaching import fault_title, measurement_title, rule_for
from app.faults import METRICS
from app.lifts import LIFT_LABELS
from app.pipeline import AnalysisOutcome
from app.pose_evidence import POSE_EVIDENCE_NOTE
from app.safety import mentions_pain

FALLBACK_NOTE = "Coaching feedback isn't available for this video. Here are your measurements."
COUNT_ONLY_NOTE = "This camera view supported a rep count. Form feedback is unavailable."
PROFESSIONAL_MESSAGE = ("You mentioned pain or an injury. Please see a doctor or physical therapist "
                        "before you keep training this lift.")
PASSED = ("passed_first_try", "passed_after_retry")


def _fault_view(fault, reps, supporting, measurements) -> dict:
    rule = rule_for(fault.lift, fault.id)
    view = {"fault_id": fault.id, "title": fault_title(fault), "category": fault.category, "safety": fault.safety,
            "reps": list(reps), "observation": rule.observation, "corrections": [rule.correction]}
    if supporting:
        label = measurement_title(fault.metric, fault.metric_label, fault.unit)
        view["evidence"] = {"metric": supporting.metric, "label": label,
                            "rep": supporting.rep, "value": measurements[supporting.rep - 1].metrics[supporting.metric],
                            "threshold": fault.threshold,
                            "direction": fault.direction, "unit": fault.unit or "thigh lengths"}
    return view


def _measurement_columns(outcome: AnalysisOutcome) -> list[dict]:
    m = outcome.measurements
    blocked = {outcome.catalog.get(outcome.measurements.analysis_lift, check.check).metric
               for check in outcome.not_measured if outcome.catalog.get(outcome.measurements.analysis_lift, check.check)}
    definitions = {"knee_angle_min_deg": ("Knee angle", "°"), "hip_angle_min_deg": ("Hip angle", "°"),
                   "elbow_angle_min_deg": ("Elbow angle", "°")}
    for fault in outcome.catalog.all_for(m.analysis_lift):
        definitions.setdefault(fault.metric, (fault.metric_label, fault.unit or "thigh lengths"))
    specs = METRICS[m.analysis_lift]
    return [{"metric": metric, "label": measurement_title(metric, label, unit), "unit": unit}
            for metric, (label, unit) in definitions.items()
            if metric in specs and m.camera_angle in specs[metric].views and metric not in blocked
            and any(isinstance(rep.metrics.get(metric), (int, float)) and math.isfinite(rep.metrics[metric]) for rep in m.reps)]


def build_result_view(outcome: AnalysisOutcome, note: str | None) -> dict:
    m = outcome.measurements
    lift = m.analysis_lift
    status = outcome.final_status
    show_form = status != "unanalyzable" and not (m.rep_count_only or outcome.evidence_unreliable)
    columns = _measurement_columns(outcome) if show_form else []
    public_metrics = {column["metric"] for column in columns}
    view = {
        "final_status": status,
        "lift": m.lift,
        "lift_label": LIFT_LABELS[m.lift],
        "camera_angle": m.camera_angle if status != "unanalyzable" else None,
        "rep_count": m.rep_count,
        "measurement_quality": {
            "source": "pose_estimate", "independently_verified": False,
            "segmentation_reliable": m.segmentation_reliable,
            "notes": list(m.segmentation_notes),
        },
        "unanalyzable_reason": outcome.unanalyzable_reason,
        "top_fix": None,
        "cue": None,
        "explanation": None,
        "no_major_issues": False,
        "other_faults": [],
        "not_measured": [c.to_dict() for c in outcome.not_measured],
        "rep_breakdown": None,
        "measurements": [r.to_view() | {"metrics": {k: v for k, v in r.metrics.items() if k in public_metrics}}
                         for r in m.reps] if show_form else [],
        "measurement_columns": columns,
        "annotated_frame": None,
        "professional_message": PROFESSIONAL_MESSAGE if mentions_pain(note) else None,
        "fallback_note": FALLBACK_NOTE if status == "fallback" else None,
    }
    if status == "fallback" and m.rep_count_only:
        view["fallback_note"] = COUNT_ONLY_NOTE
    if outcome.evidence_unreliable:
        view["fallback_note"] = POSE_EVIDENCE_NOTE
    if not show_form:
        return view

    unmeasured = {c.check for c in outcome.not_measured}
    catalog = outcome.catalog  # the fault list the analysis ran with
    faults_by_rep: dict[int, list[str]] = {}

    def mark(fault, reps):
        for r in reps:
            faults_by_rep.setdefault(r, []).append(fault_title(fault))

    out = outcome.output if status in PASSED else None
    if out:
        top = catalog.get(lift, out.top_fault_id) if out.top_fault_id else None
        if top and top.id not in unmeasured:
            view["top_fix"] = _fault_view(top, out.fault_reps, out.supporting_measurement, m.reps)
            view["cue"] = out.cue
            mark(top, out.fault_reps)
        view["explanation"] = out.explanation
        for c in out.other_faults:
            fault = catalog.get(lift, c.fault_id)
            if fault and fault.id not in unmeasured:
                view["other_faults"].append(_fault_view(fault, c.reps, c.supporting_measurement, m.reps))
                mark(fault, c.reps)
        view["no_major_issues"] = view["top_fix"] is None and not view["other_faults"]
        if outcome.annotation and view["top_fix"]:
            view["annotated_frame"] = outcome.annotation.to_dict()
    else:
        # Fallback: no AI text, only what the measurements themselves confirm.
        for fault_id, reps in outcome.confirmed.items():
            mark(catalog.get(lift, fault_id), reps)

    view["rep_breakdown"] = build_rep_breakdown(m.reps, faults_by_rep)
    return view
