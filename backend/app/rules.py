"""Plain rules over the measurements: which checks can't be measured, and which faults are confirmed."""
from __future__ import annotations

from dataclasses import dataclass

from app.coaching import rule_for
from app.faults import FaultCatalog, faults_for
from app.measure import GROUPS, SetMeasurements
from app.pose import Landmark, PoseFrame

VIEW_ORDER = ("side", "front", "angled")
NO_BAR_REASON = "no bar on your back (your hands aren't at your shoulders)"


@dataclass(frozen=True)
class NotMeasured:
    check: str   # fault id
    name: str
    reason: str

    def to_dict(self) -> dict:
        return {"check": self.check, "name": self.name, "reason": self.reason}


def not_measured_checks(m: SetMeasurements, catalog: FaultCatalog | None = None) -> list[NotMeasured]:
    out = []
    for fault in faults_for(m.lift, catalog):
        if m.camera_angle not in fault.views:
            views = " or ".join(v for v in VIEW_ORDER if v in fault.views)
            out.append(NotMeasured(fault.id, fault.name, f"needs a {views} view"))
            continue
        unclear = [g for g in fault.joints if g in m.low_confidence_groups]
        if unclear:
            out.append(NotMeasured(fault.id, fault.name,
                                   f"{' and '.join(unclear)} not clearly visible (pose confidence below 0.5)"))
            continue
        if fault.metric == "bar_drift_ratio" and not m.holds_bar:
            out.append(NotMeasured(fault.id, fault.name, NO_BAR_REASON))
    return out


def confirm_faults(m: SetMeasurements, not_measured: list[NotMeasured],
                   catalog: FaultCatalog | None = None) -> dict[str, list[int]]:
    """fault id -> reps on which the measurements cross the fault's threshold (measurable faults only)."""
    skip = {c.check for c in not_measured}
    confirmed: dict[str, list[int]] = {}
    for fault in faults_for(m.lift, catalog):
        if fault.id in skip:
            continue
        reps = [r.rep for r in m.reps if fault.is_confirmed(r.metrics.get(fault.metric))]
        if reps:
            confirmed[fault.id] = reps
    return confirmed


def coaching_evidence(m: SetMeasurements, frames: dict[int, PoseFrame], catalog: FaultCatalog,
                      trusted: dict[int, dict[str, Landmark]]):
    """Require an assessable claim and an observed frame before offering a measured fault as coaching."""
    unmeasured = not_measured_checks(m, catalog)
    unavailable = {check.check for check in unmeasured}
    confirmed = {}
    invalid_finding = False
    unstable_reps = set()
    for fault in faults_for(m.lift, catalog):
        if fault.id in unavailable:
            continue
        rule = rule_for(m.lift, fault.id)
        if rule.unavailable:
            unmeasured.append(NotMeasured(fault.id, fault.name, rule.unavailable))
            continue
        observed = []
        for rep in m.reps:
            index = rep.worst_frames.get(fault.metric)
            value = rep.metrics.get(fault.metric)
            frame = frames.get(index)
            points = trusted.get(index, {})
            visible = [all(GROUPS[joint][side] in points for joint in fault.joints) for side in (0, 1)]
            joints_visible = all(visible) if fault.metric == "wrist_height_diff_ratio" else any(visible)
            if (value is not None and frame is not None and rep.start_frame <= index <= rep.end_frame
                    and rep.start_time <= frame.timestamp <= rep.end_time and joints_visible):
                observed.append((rep.rep, value))
            elif fault.is_confirmed(value):
                invalid_finding = True
                if not points:
                    unstable_reps.add(rep.rep)
        if not observed:
            unmeasured.append(NotMeasured(fault.id, fault.name, "no clear measurement frame in a repetition"))
            continue
        flagged = [rep for rep, value in observed if fault.is_confirmed(value)]
        if flagged:
            confirmed[fault.id] = flagged
    # When a candidate's frame has no reliable body at all, another measurement from
    # the same rep should not become a substitute annotation for it.
    confirmed = {fault_id: supported for fault_id, reps in confirmed.items()
                 if (supported := [rep for rep in reps if rep not in unstable_reps])}
    return unmeasured, confirmed, invalid_finding
