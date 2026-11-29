"use client";

import { useState } from "react";

import { liftNoun } from "@/lib/lifts";
import type { PreviousCuePromptData, TriedCue } from "@/lib/types";

type Props = { prompt: PreviousCuePromptData; onAnswer: (analysisId: string, tried: TriedCue) => Promise<void> };

export function PreviousCuePrompt({ prompt, onAnswer }: Props) {
  const [done, setDone] = useState(false);
  if (done) return <p className="alert-ok">Thanks!</p>;
  const answer = async (tried: TriedCue) => {
    await onAnswer(prompt.analysis_id, tried);
    setDone(true);
  };
  return (
    <section aria-label="Previous cue" className="card space-y-3 border-l-4 border-l-volt-400 p-4 text-sm">
      <p>{`Last ${liftNoun(prompt.lift)}, your cue was “${prompt.cue}”. Did you try it?`}</p>
      <div className="flex gap-2">
        {([["yes", "Yes"], ["no", "No"], ["not_yet", "Not yet"]] as const).map(([value, label]) => (
          <button key={value} type="button" onClick={() => void answer(value)}
            className="btn btn-secondary btn-sm">{label}</button>
        ))}
      </div>
    </section>
  );
}
