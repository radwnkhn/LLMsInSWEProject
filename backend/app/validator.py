"""Checks every LLM reply against the measurements. Plain code: no LLM, no network.

Each problem becomes a ValidationIssue whose message is sent back to the LLM word for word.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from app.coaching import NO_FAULT_OBSERVATION, rule_for
from app.faults import DEFAULT_CATALOG, FaultCatalog
from app.lifts import LIFT_NOUNS, with_article
from app.llm.schema import CoachOutput, ValidationIssue, parse_coach_output, validate_output_dict
from app.measure import RepMeasurement, SetMeasurements
from app.rules import NotMeasured
from app.safety import find_medical_language, mentions_pain

__all__ = ["ValidationContext", "ValidationIssue", "ValidationResult", "build_validation_context", "validate"]

MAX_CUE_WORDS = 12
DEGREE_TOLERANCE = 1.0
RATIO_TOLERANCE = 0.02
_DEGREES = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:°|degrees?\b)", re.IGNORECASE)
_REP_REF = re.compile(r"\brep\s*#?\s*(\d+)\b", re.IGNORECASE)
_REP_TOTAL = re.compile(r"\b(all\s+)?(\d+)\s+reps\b", re.IGNORECASE)
_PROFESSIONAL = re.compile(r"\b(doctor|physician|physical therapist|physiotherapist|physio)\b", re.IGNORECASE)
_KNEE_CAVE = r"knees? cav(?:e[ds]?|ing)(?: inward)?"
_UNAVAILABLE_EVIDENCE = re.compile(
    r"\b(?:can't|couldn't|cannot|could not|unable to)\s+(?:reliably\s+)?"
    r"(?:assess|evaluate|measure|confirm|determine|see)\s+(?:the\s+)?$", re.IGNORECASE,
)


@dataclass
class ValidationContext:
    lift: str                      # SetMeasurements.analysis_lift
    camera_angle: str
    rep_count: int
    reps: list[RepMeasurement]
    not_measured: list[NotMeasured]
    confirmed: dict[str, list[int]]
    note_mentions_pain: bool
    catalog: FaultCatalog = DEFAULT_CATALOG  # the fault list this analysis started with (US-25)
    measurement_issues: list[str] = field(default_factory=list)
    reviewed_coaching: bool = False


@dataclass
class ValidationResult:
    issues: list[ValidationIssue] = field(default_factory=list)
    output: CoachOutput | None = None

    @property
    def ok(self) -> bool:
        return self.output is not None and not self.issues

    @property
    def messages(self) -> list[str]:
        return [i.message for i in self.issues]


def build_validation_context(m: SetMeasurements, not_measured: list[NotMeasured],
                             confirmed: dict[str, list[int]], note: str | None,
                             catalog: FaultCatalog | None = None, *, reviewed_coaching: bool = False) -> ValidationContext:
    return ValidationContext(lift=m.analysis_lift, camera_angle=m.camera_angle, rep_count=m.rep_count,
                             reps=list(m.reps), not_measured=list(not_measured), confirmed=dict(confirmed),
                             note_mentions_pain=mentions_pain(note), catalog=catalog or DEFAULT_CATALOG,
                             measurement_issues=measurement_issues(m), reviewed_coaching=reviewed_coaching)


def measurement_issues(m: SetMeasurements, *, include_form: bool = True) -> list[str]:
    issues = [] if m.segmentation_reliable else (m.segmentation_notes or ["Rep segmentation is uncertain."])
    previous_end = -1
    previous_time = 0.0
    for n, r in enumerate(m.reps, 1):
        if (r.rep != n or r.start_frame < 0 or not previous_end <= r.start_frame < r.turn_frame < r.end_frame
                or not previous_time <= r.start_time < r.end_time
                or any(not math.isfinite(v) for v in (r.start_time, r.end_time))
                or (include_form and any(i < r.start_frame or i > r.end_frame for i in r.worst_frames.values()))):
            issues = [*issues, "Rep intervals or evidence frames are inconsistent."]
        if include_form and any(v is not None and not math.isfinite(v) for v in r.metrics.values()):
            issues = [*issues, "A movement measurement is not finite."]
        previous_end = r.end_frame
        previous_time = r.end_time
    return list(dict.fromkeys(issues))


def validate(raw: str | dict, ctx: ValidationContext) -> ValidationResult:
    parse = parse_coach_output if isinstance(raw, str) else validate_output_dict
    out, issues = parse(raw, lift=ctx.lift)
    if out is None:
        return ValidationResult(issues=issues)
    issues = []

    def add(code, message):
        issues.append(ValidationIssue(code, message))

    for message in ctx.measurement_issues:
        add("unreliable_measurements", message)

    if out.lift != ctx.lift:
        add("lift_mismatch", f"feedback says {LIFT_NOUNS[out.lift]} but the video shows {with_article(LIFT_NOUNS[ctx.lift])}")
    if out.camera_angle != ctx.camera_angle:
        add("camera_angle_mismatch",
            f"feedback says the camera angle is {out.camera_angle} but it was measured as {ctx.camera_angle}")
    if out.rep_count != ctx.rep_count:
        add("rep_count", f"feedback says {out.rep_count} reps but {ctx.rep_count} were detected")

    citations = []
    if out.top_fault_id is not None:
        citations.append((out.top_fault_id, out.fault_reps, out.supporting_measurement))
    citations += [(c.fault_id, c.reps, c.supporting_measurement) for c in out.other_faults]
    unmeasured = {c.check: c for c in ctx.not_measured}
    cited_ok = []
    for fault_id, reps, supporting in citations:
        fault = ctx.catalog.get(ctx.lift, fault_id)
        if fault is None:
            add("unknown_fault", f"'{fault_id}' is not on the {LIFT_NOUNS[ctx.lift]} fault list")
            continue
        if not fault.enabled:
            add("fault_disabled", f"{fault.short_name} ('{fault_id}') is disabled and can't be reported; "
                                  f"cite only faults from fault_list")
            continue
        if fault_id in unmeasured:
            add("not_measurable", f"{fault.short_name} can't be measured: {unmeasured[fault_id].reason}")
            continue
        cited_ok.append(fault)
        _check_reps(fault, reps, ctx, add)
        _check_supporting(fault, reps, supporting, ctx, add)

    _check_text_numbers(out, ctx, add)
    _check_text_faults(out, ctx, add)
    _check_safety_first(out, cited_ok, ctx, add)
    if ctx.reviewed_coaching:
        _check_reviewed_coaching(out, ctx, add)

    if out.top_fault_id is not None:
        words = out.cue.split()
        if not words:
            add("missing_cue", "a cue for the next set is required with the top fix")
        elif len(words) > MAX_CUE_WORDS:
            add("cue_too_long", f"cue has {len(words)} words; the limit is {MAX_CUE_WORDS}")

    for text in (out.cue, out.explanation, out.professional_recommendation):
        for phrase in find_medical_language(text):
            add("medical_language", f'feedback contains medical or injury-prediction language: "{phrase}"')

    if ctx.note_mentions_pain and not _PROFESSIONAL.search(out.professional_recommendation or ""):
        add("missing_referral",
            "the lifter mentioned pain, so professional_recommendation must recommend seeing a doctor or physical therapist")

    return ValidationResult(issues=issues, output=out)


def _check_reps(fault, reps, ctx, add):
    if not reps:
        add("fault_not_confirmed", f"{fault.short_name} must cite at least one rep")
    for r in reps:
        if not 1 <= r <= ctx.rep_count:
            add("rep_out_of_range", f"rep {r} cited for {fault.short_name}, but only {ctx.rep_count} reps were detected")
            continue
        value = ctx.reps[r - 1].metrics.get(fault.metric)
        if value is None:
            add("fault_not_confirmed", f"{fault.short_name} cited on rep {r}, but {fault.metric_label} wasn't measured on that rep")
        elif not fault.is_confirmed(value):
            add("fault_not_confirmed", f"{fault.short_name} cited on rep {r}, but measured {fault.metric_label} is "
                                       f"{fault.format_value(value)} (threshold {fault.format_value(fault.threshold)})")
        elif ctx.reviewed_coaching and r not in ctx.confirmed.get(fault.id, []):
            add("fault_not_confirmed", f"{fault.short_name} has no clear supporting frame on rep {r}")


def _check_supporting(fault, reps, s, ctx, add):
    if s is None:
        add("number_mismatch", f"{fault.short_name} needs a supporting measurement")
        return
    if s.metric != fault.metric:
        add("number_mismatch", f"supporting measurement for {fault.short_name} must be {fault.metric}, not {s.metric}")
        return
    if s.rep not in reps or not 1 <= s.rep <= ctx.rep_count:
        add("number_mismatch", f"supporting measurement is from rep {s.rep}, which isn't a cited rep for {fault.short_name}")
        return
    measured = ctx.reps[s.rep - 1].metrics.get(fault.metric)
    tolerance = DEGREE_TOLERANCE if fault.unit == "°" else RATIO_TOLERANCE
    if measured is None or abs(s.value - measured) > tolerance:
        shown = "not measured" if measured is None else f"{measured:.1f}"
        add("number_mismatch", f"supporting measurement says {fault.metric_label} is {s.value:g} on rep {s.rep}, "
                               f"but the measured value is {shown}")


def _check_text_numbers(out, ctx, add):
    citations = [(out.top_fault_id, out.fault_reps), *((c.fault_id, c.reps) for c in out.other_faults)]
    cited_reps = {rep for fault_id, reps in citations if fault_id for rep in reps}
    angles = [ctx.reps[rep - 1].metrics.get(fault.metric) for fault_id, reps in citations
              if (fault := ctx.catalog.get(ctx.lift, fault_id)) and fault.unit == "°"
              for rep in reps if 1 <= rep <= len(ctx.reps)]
    text = " ".join(t for t in (out.cue, out.explanation, out.professional_recommendation) if t)
    for m in _DEGREES.finditer(text):
        if not any(a is not None and abs(float(m.group(1)) - a) <= DEGREE_TOLERANCE for a in angles):
            add("number_mismatch", f"text mentions {m.group(1)}°, which doesn't match a cited measured angle")
    for m in _REP_REF.finditer(text):
        n = int(m.group(1))
        if not 1 <= n <= ctx.rep_count:
            add("number_mismatch", f"text mentions rep {n}, but only {ctx.rep_count} reps were detected")
        elif n not in cited_reps:
            add("unsupported_rep_reference", f"text mentions rep {n} without a supporting fault citation")
    for m in _REP_TOTAL.finditer(text):
        n = int(m.group(2))
        if n > ctx.rep_count or (m.group(1) and n != ctx.rep_count):
            add("number_mismatch", f"text mentions {n} reps, but {ctx.rep_count} were detected")


def _check_reviewed_coaching(out, ctx, add):
    ids = [c.fault_id for c in out.other_faults]
    if len(ids) > 2 or len(set(ids)) != len(ids) or out.top_fault_id in ids:
        add("fault_selection", "show one top fault and at most two different additional faults")
    if out.top_fault_id is None:
        if ctx.confirmed or out.cue or out.fault_reps or out.supporting_measurement or ids:
            add("contradictory_feedback", "choose a top fault when supported faults exist, otherwise leave all fault fields and cue empty")
        observation = NO_FAULT_OBSERVATION
    else:
        rule = rule_for(ctx.lift, out.top_fault_id)
        if out.cue != rule.cue:
            add("unreviewed_cue", f"copy the reviewed cue for the top fault exactly: {rule.cue}")
        observation = rule.observation
        if out.explanation.lstrip().lower().startswith(("no supported faults", "no faults", "no major issues")):
            add("contradictory_feedback", "the explanation must reflect the reported top fault")
    if out.explanation != observation:
        add("unreviewed_explanation", f"copy the reviewed observation exactly: {observation}")


def _check_text_faults(out, ctx, add):
    """Catch catalog claims in prose that bypass the structured fault citations."""
    citations = {item.fault_id for item in out.other_faults} | {out.top_fault_id}
    text = "\n".join(filter(None, (out.explanation, out.cue, out.professional_recommendation))).replace("’", "'")
    for fault in ctx.catalog.all_for(ctx.lift):
        if fault.id in citations:
            continue  # The structured citation has its own evidence checks above.
        phrases = [re.escape(fault.name), re.escape(fault.short_name), re.escape(fault.id)]
        if fault.id == "knee_cave":
            phrases.append(_KNEE_CAVE)
        mentions = re.finditer(r"\b(?:" + "|".join(phrases) + r")\b", text, flags=re.IGNORECASE)
        if any(not _UNAVAILABLE_EVIDENCE.search(text[:mention.start()]) for mention in mentions):
            add("unsupported_text_fault", f"text mentions {fault.short_name} without a supported fault citation; "
                                          "describe only the cited findings")


def _check_safety_first(out, cited, ctx, add):
    safety = [f for f in (ctx.catalog.get(ctx.lift, fid) for fid in ctx.confirmed) if f and f.safety and f.enabled]
    safety += [f for f in cited if f.safety and f not in safety]
    top = ctx.catalog.get(ctx.lift, out.top_fault_id) if out.top_fault_id else None
    if safety and not (top and top.safety):
        for f in safety:
            add("safety_order", f"{f.short_name} is a safety fault and must be the top fix")
