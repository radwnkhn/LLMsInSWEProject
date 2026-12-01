import type { Lift } from "@/lib/types";

export type FilmingGuide = { tips: string[]; image?: string; imageAlt?: string; caption: string };

export const FILMING_GUIDES: Record<Lift, FilmingGuide> = {
  squat: {
    tips: [
      "Film from a side view so we can see your hips, knees and back.",
      "Set the phone at hip height, about 3 m (10 ft) away.",
      "Keep your whole body and the bar in frame, head to feet, on every rep.",
      "Want knee-cave checks? Film another set from the front.",
    ],
    image: "/framing/squat.svg",
    caption: "Side view · phone at hip height · whole body and bar in frame",
    imageAlt: "Example of correct framing for a squat",
  },
  deadlift: {
    tips: [
      "Film from a side view so we can see your back and the bar path.",
      "Set the phone at hip height, about 3 m (10 ft) away.",
      "Keep your whole body and the bar in frame, plates on the floor included.",
      "Start recording before you set up so the first pull is in the video.",
    ],
    image: "/framing/deadlift.svg",
    caption: "Side view · phone at hip height · plates and feet in frame",
    imageAlt: "Example of correct framing for a deadlift",
  },
  bench_press: {
    tips: [
      "Film from a side view, level with the bench.",
      "Set the phone at hip height (about bench height), 2 m (6 ft) away.",
      "Keep your whole body and the bar in frame, bar at lockout included.",
      "Want elbow-flare checks? Film another set from behind your head.",
    ],
    image: "/framing/bench_press.svg",
    caption: "Side view · level with the bench · bar at lockout in frame",
    imageAlt: "Example of correct framing for a bench press",
  },
  overhead_press: {
    tips: [
      "Film from a side view so we can see your back, arms and the bar path.",
      "Set the phone at hip height, about 3 m (10 ft) away, so the bar at lockout still fits.",
      "Keep your whole body and the bar in frame, feet to the bar at lockout above your head.",
      "Stand side-on to the camera, not angled, so your lean and elbows can be measured.",
    ],
    image: "/framing/overhead_press.svg",
    caption: "Side view · phone at hip height · bar at lockout in frame",
    imageAlt: "Example of correct framing for an overhead press",
  },
  romanian_deadlift: {
    tips: [
      "Film from a side view so we can see your hips, knees, back and the bar.",
      "Set the phone at hip height, about 3 m (10 ft) away.",
      "Keep your whole body and the bar in frame at the bottom of every rep.",
      "Start standing tall with the bar, so every hinge is in the video.",
    ],
    image: "/framing/romanian_deadlift.svg",
    caption: "Side view · phone at hip height · bar and feet in frame",
    imageAlt: "Example of correct framing for a Romanian deadlift",
  },
  bicep_curl: {
    tips: [
      "Film a standing curl from a side view with the camera level at about waist height.",
      "Keep your hip and the shoulder, elbow and wrist on the camera-facing side visible throughout the set.",
      "Start with your arm down and include the full lowering phase. The count follows one visible arm.",
      "Rep counting and form feedback are still being validated.",
    ],
    image: "/framing/bicep_curl.svg",
    caption: "Side view · hips and camera-facing arm in frame",
    imageAlt: "Example of correct framing for a bicep curl",
  },
  push_up: {
    tips: [
      "Film a standard floor push-up from a side view. Put the phone near body height.",
      "Keep your whole body in frame with the near shoulder, elbow, wrist, hip and ankle visible.",
      "Start in a high plank on your toes and finish at the top after the last rep.",
    ],
    image: "/framing/push_up.svg",
    caption: "Side view · phone near floor level · whole body in frame",
    imageAlt: "Example of correct framing for a push-up",
  },
  lateral_raise: {
    tips: [
      "Film a standing two-arm lateral raise from a front view with the camera level at about waist height.",
      "Keep your hips, shoulders and both arms in frame. Leave room for both wrists at the top of the raise.",
      "Start and end with both arms down, and raise both arms together.",
      "Rep counting and form feedback are still being validated.",
    ],
    image: "/framing/lateral_raise.svg",
    caption: "Front view · hips and both arms in frame",
    imageAlt: "Example of correct framing for a lateral raise",
  },
};
