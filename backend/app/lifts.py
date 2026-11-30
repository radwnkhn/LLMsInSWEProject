"""The lifts the app analyzes."""
from typing import Literal, get_args

OriginalLift = Literal["squat", "deadlift", "bench_press", "overhead_press", "romanian_deadlift"]
UpperBodyLift = Literal["bicep_curl", "push_up", "lateral_raise"]
Lift = OriginalLift | UpperBodyLift
ORIGINAL_LIFTS: tuple[str, ...] = get_args(OriginalLift)
UPPER_BODY_LIFTS: tuple[str, ...] = get_args(UpperBodyLift)
LIFTS = (*ORIGINAL_LIFTS, *UPPER_BODY_LIFTS)
LIFT_LABELS = {"squat": "Squat", "deadlift": "Deadlift", "bench_press": "Bench Press",
               "overhead_press": "Overhead Press", "romanian_deadlift": "Romanian Deadlift",
               "bicep_curl": "Bicep Curl", "push_up": "Push-up", "lateral_raise": "Lateral Raise"}
# Used in sentences: "the video shows a bench press".
LIFT_NOUNS = {"squat": "squat", "deadlift": "deadlift", "bench_press": "bench press",
              "overhead_press": "overhead press", "romanian_deadlift": "Romanian deadlift",
              "bicep_curl": "bicep curl", "push_up": "push-up", "lateral_raise": "lateral raise"}


def with_article(noun: str) -> str:
    """'a squat', 'an overhead press'."""
    return f"{'an' if noun[:1].lower() in 'aeiou' else 'a'} {noun}"
