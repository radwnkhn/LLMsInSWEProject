"use client";

import { useEffect, useRef, useState } from "react";

import type { ProcessingStage } from "@/lib/types";

const STEPS = [
  { id: "uploading", label: "Uploading", detail: "Sending your video" },
  { id: "measuring", label: "Measuring", detail: "Tracking movement and reps" },
  { id: "writing_feedback", label: "Writing feedback", detail: "Preparing a coaching cue" },
  { id: "checking", label: "Checking", detail: "Validating the evidence" },
] as const;

// "preparing": every byte is sent and the server is blurring faces and tracking joints before the analysis starts.
type Stage = ProcessingStage | "uploading" | "preparing" | null;

// One bar for the whole job. Each stage owns a slice of it; sending the bytes fills the first slice exactly, and
// the server stages (which report no percentage) ease toward the end of their slice so the bar never sits still
// or reaches 100% while work remains. `null` is a queued analysis that hasn't started measuring yet.
const SLICES: Record<Exclude<Stage, null> | "queued", [number, number]> = {
  uploading: [0, 30],
  preparing: [30, 55],
  queued: [55, 60],
  measuring: [60, 70],
  writing_feedback: [70, 88],
  checking: [88, 97],
};
const EASE_SECONDS = 15;

function statusText(stage: Stage, current: number) {
  if (stage === "uploading") return "Uploading your video…";
  if (stage === "preparing") return "Preparing your video…";
  return `Analyzing your set… ${current < 0 ? "Waiting to measure" : STEPS[current].label}…`;
}

export function AnalysisProgress({ stage, uploadPercent }: { stage: Stage; uploadPercent?: number }) {
  const current = STEPS.findIndex((step) => step.id === (stage === "preparing" ? "measuring" : stage));
  // A queued analysis has finished uploading even though measuring hasn't started.
  const doneBefore = stage === null ? 1 : current;
  const detail = stage === "preparing" ? "Blurring faces and tracking your joints" : current >= 0 ? STEPS[current].detail : null;

  const [stageStart, setStageStart] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  const [shownStage, setShownStage] = useState(stage);
  if (shownStage !== stage) {
    setShownStage(stage);
    setStageStart(Date.now());
    setNow(Date.now());
  }
  useEffect(() => {
    if (stage === "uploading") return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [stage]);

  const [from, to] = SLICES[stage ?? "queued"];
  const fraction = stage === "uploading"
    ? Math.min(100, Math.max(0, uploadPercent ?? 0)) / 100
    : 1 - Math.exp(-Math.max(0, now - stageStart) / 1000 / EASE_SECONDS);
  // Rewriting feedback after a failed check moves the stage back; the bar holds its place instead.
  const highest = useRef(0);
  highest.current = Math.max(highest.current, Math.round(from + (to - from) * fraction));
  const percent = highest.current;

  return (
    <section className="analysis-progress">
      <p role="status" aria-live="polite" className="flex items-center gap-2.5 text-lg font-bold tracking-tight">
        <span aria-hidden="true" className="size-2.5 shrink-0 rounded-full bg-volt-400" />
        {statusText(stage, current)}
      </p>
      {detail && <p className="-mt-3 text-sm text-white/75">{detail}</p>}
      <div role="progressbar" aria-label="Overall progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}
        className="h-2.5 overflow-hidden rounded-full bg-white/15">
        <div className="h-full rounded-full bg-volt-400 transition-[width] duration-500" style={{ width: `${percent}%` }} />
      </div>
      <ol aria-label="Analysis progress">
        {STEPS.map((step, index) => (
          <li key={step.id} className="analysis-step" aria-label={index < doneBefore ? `${step.label} complete` : undefined}
            data-state={index === current ? "current" : index < doneBefore ? "complete" : "waiting"}>
            <span aria-current={index === current ? "step" : undefined}>{step.label}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
