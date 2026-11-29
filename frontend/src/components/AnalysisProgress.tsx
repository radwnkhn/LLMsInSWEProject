import type { ProcessingStage } from "@/lib/types";

const STEPS = [
  { id: "uploading", label: "Uploading" },
  { id: "measuring", label: "Measuring" },
  { id: "writing_feedback", label: "Writing feedback" },
  { id: "checking", label: "Checking" },
] as const;

export function AnalysisProgress({ stage }: { stage: ProcessingStage | "uploading" | null }) {
  const current = STEPS.findIndex((step) => step.id === stage);
  return (
    <section className="card space-y-4 p-5">
      <p role="status" aria-live="polite" className="flex items-center gap-2.5 text-sm font-medium text-ink">
        <span aria-hidden="true" className="relative flex size-2.5"><span className="absolute inline-flex size-full animate-ping rounded-full bg-volt-400 opacity-75" /><span className="relative inline-flex size-2.5 rounded-full bg-volt-500" /></span>
        {stage === "uploading" ? "Uploading your video…" : `Analyzing your set… ${current < 0 ? "Waiting to measure" : STEPS[current].label}…`}
      </p>
      <ol aria-label="Analysis progress" className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        {STEPS.map((step, index) => (
          <li key={step.id} className={`rounded-xl border px-3 py-2.5 text-center text-xs font-medium transition sm:text-sm ${index === current
            ? "border-ink bg-ink font-semibold text-volt-400 shadow-md"
            : index < current || (current < 0 && index === 0)
              ? "border-volt-400/60 bg-volt-200/60 text-volt-700"
              : "border-black/[0.06] bg-white/60 text-zinc-400"}`}>
            <span aria-current={index === current ? "step" : undefined}>{step.label}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
