import type { ProcessingStage } from "@/lib/types";

const STEPS = [
  { id: "uploading", label: "Uploading", detail: "Sending your video" },
  { id: "measuring", label: "Measuring", detail: "Tracking movement and reps" },
  { id: "writing_feedback", label: "Writing feedback", detail: "Preparing a coaching cue" },
  { id: "checking", label: "Checking", detail: "Validating the evidence" },
] as const;

// "preparing": every byte is sent and the server is blurring faces and tracking joints before the analysis starts.
type Stage = ProcessingStage | "uploading" | "preparing" | null;

function statusText(stage: Stage, current: number) {
  if (stage === "uploading") return "Uploading your video…";
  if (stage === "preparing") return "Preparing your video…";
  return `Analyzing your set… ${current < 0 ? "Waiting to measure" : STEPS[current].label}…`;
}

export function AnalysisProgress({ stage }: { stage: Stage }) {
  const current = STEPS.findIndex((step) => step.id === (stage === "preparing" ? "measuring" : stage));
  const detail = stage === "preparing" ? "Blurring faces and tracking your joints" : current >= 0 ? STEPS[current].detail : null;
  return (
    <section className="analysis-progress">
      <p role="status" aria-live="polite" className="flex items-center gap-2.5 text-lg font-bold tracking-tight">
        <span aria-hidden="true" className="size-2.5 shrink-0 rounded-full bg-volt-400" />
        {statusText(stage, current)}
      </p>
      {detail && <p className="-mt-3 text-sm text-white/75">{detail}</p>}
      <ol aria-label="Analysis progress">
        {STEPS.map((step, index) => (
          <li key={step.id} className="analysis-step" aria-label={index < current ? `${step.label} complete` : undefined}
            data-state={index === current ? "current" : index < current ? "complete" : "waiting"}>
            <span aria-current={index === current ? "step" : undefined}>{step.label}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
