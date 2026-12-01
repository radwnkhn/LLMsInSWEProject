"""Reviewed wording for the saved fault catalog. Cutoffs remain in app.faults."""

from dataclasses import dataclass

from app.faults import Fault


@dataclass(frozen=True)
class CoachingRule:
    observation: str
    correction: str
    cue: str
    sources: tuple[str, ...] = ()
    unavailable: str | None = None
    title: str | None = None


SQUAT = "https://pmc.ncbi.nlm.nih.gov/articles/PMC10987311/"
SQUAT_GUIDE = "https://www.strongerbyscience.com/how-to-squat/"
DEADLIFT = "https://doi.org/10.1249/FIT.0000000000000570"
ACE_DEADLIFT = "https://www.acefitness.org/continuing-education/certified/december-2024/8762/the-ace-do-it-better-series-the-deadlift/"
SPINE = "https://pubmed.ncbi.nlm.nih.gov/31775556/"
BENCH = "https://www.strongerbyscience.com/how-to-bench/"
NSCA = "https://www.nsca.com/contentassets/116c55d64e1343d2b264e05aaf158a91/basics_of_strength_and_conditioning_manual.pdf"
OHP = "https://www.acefitness.org/resources/everyone/exercise-library/71/standing-shoulder-press/"
RDL = "https://www.acefitness.org/resources/everyone/exercise-library/317/romanian-deadlift/"
CURL = "https://www.acefitness.org/resources/everyone/exercise-library/70/bicep-curl/"
PUSH_UP = "https://www.acefitness.org/resources/everyone/exercise-library/41/push-up/"
RAISE = "https://www.acefitness.org/resources/everyone/exercise-library/26/lateral-raise/"
NO_FAULT_OBSERVATION = "No supported faults were identified in the checks this view could measure."
CUSTOM_RULE = CoachingRule("The saved measurement flagged the listed repetitions.",
                           "Review the marked rep before choosing a technique change.",
                           "Move with control through every rep")
SPINE_UNAVAILABLE = "the head and torso landmarks do not measure spinal curvature"

RULES: dict[tuple[str, str], CoachingRule] = {
    ("squat", "knee_cave"): CoachingRule(
        "The front-view estimate showed the knees shifting inward.",
        "Keep pressure across the whole foot and let the knees follow the toes.",
        "Let your knees follow your toes", (SQUAT,)),
    ("squat", "hips_rise_early"): CoachingRule(
        "The torso tipped farther forward during the rise.",
        "Keep the torso angle steadier as you start to stand.",
        "Drive your chest up with your hips", (SQUAT_GUIDE,)),
    ("squat", "insufficient_depth"): CoachingRule(
        "The hip-to-knee estimate at the bottom was shallower than the saved depth target.",
        "If deeper reps match your goal, lower under control to a repeatable comfortable depth.",
        "Lower to a comfortable, repeatable depth", (SQUAT,)),
    ("squat", "excessive_forward_lean"): CoachingRule(
        "The torso leaned forward in the side-view estimate.",
        "Keep pressure balanced across the foot and stay steady through the descent.",
        "Stay balanced over your whole foot", (SQUAT, SQUAT_GUIDE)),
    ("squat", "bar_path_drift"): CoachingRule(
        "The shoulder position shifted horizontally in the side view.",
        "With a back-loaded bar, keep it settled against the back and balance over the midfoot.",
        "Keep the bar over your midfoot", (SQUAT_GUIDE,), title="Shoulder position shifts during the squat"),
    ("deadlift", "rounded_back"): CoachingRule(
        "The projected head and torso angle changed.", "Practice a repeatable braced setup with a manageable load.",
        "Brace before you pull", (ACE_DEADLIFT, SPINE), SPINE_UNAVAILABLE),
    ("deadlift", "hips_rise_early"): CoachingRule(
        "The torso tipped farther forward early in the measured pull.",
        "Set up so that your hips and chest start rising together.",
        "Let your hips and chest rise together", (DEADLIFT,), title="Torso tips forward early in the pull"),
    ("deadlift", "bar_path_drift"): CoachingRule(
        "The hand position shifted horizontally in the side view.",
        "For a barbell pull, guide the bar close along the legs with straight arms.",
        "Guide the weight close to your legs", (DEADLIFT, ACE_DEADLIFT), title="Hand position shifts during the pull"),
    ("deadlift", "incomplete_lockout"): CoachingRule(
        "The visible hip stayed bent at the top in the side-view estimate.",
        "For a full-range pull, finish standing comfortably tall.",
        "Finish tall at the top", (ACE_DEADLIFT,),
        "the hip-angle estimate cannot verify extension when the plate obscures the hip"),
    ("bench_press", "elbow_flare"): CoachingRule(
        "The projected upper-arm angle was wide in the front view.",
        "Try a comfortable grip that lets the wrists and elbows stack near the bottom.",
        "Stack wrists over elbows as you lower", ("https://doi.org/10.3389/fphys.2024.1393235", BENCH),
        "the front projection does not measure anatomical shoulder abduction"),
    ("bench_press", "bar_path_drift"): CoachingRule(
        "The wrist moved horizontally in the side view.", "Use a repeatable touch point and press up and back.",
        "Touch consistently and press up and back", (BENCH,),
        "horizontal wrist travel cannot distinguish bar drift from the normal press arc"),
    ("bench_press", "incomplete_lockout"): CoachingRule(
        "The visible elbow stayed bent near the top in the side-view estimate.",
        "Finish a full-range press by straightening the elbows smoothly through your available range.",
        "Finish with your arms comfortably straight", (NSCA,),
        "the rep-wide elbow estimate cannot reliably identify lockout"),
    ("bench_press", "uneven_press"): CoachingRule(
        "The two wrists appeared at different heights in the camera view.",
        "For a barbell press, start with an even grip and practice raising both ends together.",
        "Press both hands up together", (NSCA,), title="Wrists appear at different heights"),
    ("overhead_press", "excessive_back_arch"): CoachingRule(
        "The torso tilted backward during the press.", "Keep the ribs over your pelvis as you press overhead.",
        "Keep your ribs stacked as you press", (OHP,), "torso tilt cannot distinguish a lower-back arch"),
    ("overhead_press", "bar_path_drift"): CoachingRule(
        "The hand position shifted horizontally during the press.",
        "Guide the weight past your face and finish over your shoulders.",
        "Finish with the weight over your shoulders", (OHP,), title="Hand position shifts during the press"),
    ("overhead_press", "incomplete_lockout"): CoachingRule(
        "The visible elbow stayed bent near the top in the side-view estimate.",
        "Reach a comfortable straight-arm finish over the shoulders.",
        "Finish overhead with comfortably straight arms", (OHP, NSCA)),
    ("romanian_deadlift", "rounded_back"): CoachingRule(
        "The projected head and torso angle changed.", "Hinge to a depth you can control with a braced torso.",
        "Brace and hinge to a controlled depth", (RDL, SPINE), SPINE_UNAVAILABLE),
    ("romanian_deadlift", "knees_bend_too_much"): CoachingRule(
        "The side-view estimate showed the knees bending during the hinge.",
        "Start with a comfortable knee bend and move mostly through your hips.",
        "Keep a soft knee and push your hips back", (RDL, DEADLIFT)),
    ("romanian_deadlift", "bar_path_drift"): CoachingRule(
        "The hand position shifted horizontally in the side view.", "As you hinge, guide the load near the thighs and shins.",
        "Guide the weight close to your legs", (RDL,), title="Hand position shifts during the hinge"),
    ("bicep_curl", "curl_upper_arm_moves"): CoachingRule(
        "The visible upper arm moved away from the torso during the curl.",
        "For a strict standing curl, keep your upper arm close to your side as you lift.",
        "Keep your upper arm close to your side", (CURL,)),
    ("bicep_curl", "curl_incomplete_lowering"): CoachingRule(
        "The visible elbow stayed bent at the end of the lowering phase.",
        "Lower the weight slowly until the elbow is comfortably straight.",
        "Lower slowly until your arm is comfortably straight", (CURL,)),
    ("push_up", "push_up_shallow"): CoachingRule(
        "The visible elbow stayed relatively open at the bottom.",
        "For a full-range push-up, bend your elbows to lower your chest through a comfortable range.",
        "Lower your chest smoothly through a comfortable range", (PUSH_UP,)),
    ("push_up", "push_up_hips_out_of_line"): CoachingRule(
        "The side view showed a bend at the hips during the push-up.",
        "Brace lightly and move your shoulders and hips together as you lower and press.",
        "Move your shoulders and hips together", (PUSH_UP,)),
    ("lateral_raise", "raise_below_target"): CoachingRule(
        "An upper arm stayed below the shoulder-height target in the front view.",
        "For a shoulder-height raise, lift your upper arms toward shoulder height within a comfortable range.",
        "Raise your upper arms toward shoulder height", (RAISE,)),
    ("lateral_raise", "raise_elbows_fold"): CoachingRule(
        "An elbow showed a large bend near the top of the raise.",
        "Keep a small, comfortable bend in your elbows as you raise and lower the weights.",
        "Keep a small bend in your elbows", (RAISE,)),
}


def rule_for(lift: str, fault_id: str) -> CoachingRule:
    return RULES.get((lift, fault_id), CUSTOM_RULE)


def fault_title(fault: Fault) -> str:
    return rule_for(fault.lift, fault.id).title or fault.name


def measurement_title(metric: str, label: str, unit: str) -> str:
    if metric == "bar_drift_ratio":
        return "Horizontal pose shift"
    if unit == "°":
        return f"Projected {label.lower()}"
    return label.capitalize()
