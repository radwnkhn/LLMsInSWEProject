"use client";

import { useState, type FormEvent } from "react";

import type { FeedbackAnswer, TriedCue } from "@/lib/types";

const TRIED: { value: TriedCue; label: string }[] = [
  { value: "yes", label: "Yes" }, { value: "no", label: "No" }, { value: "not_yet", label: "Not yet" },
];

type Props = {
  initial: FeedbackAnswer | null;
  onSubmit: (answer: FeedbackAnswer) => Promise<void>;
  showCueQuestion?: boolean;
};

export function FeedbackForm({ initial, onSubmit, showCueQuestion = true }: Props) {
  const [rating, setRating] = useState<number | null>(initial?.rating ?? null);
  const [tried, setTried] = useState<TriedCue | null>(initial?.tried_cue ?? null);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await onSubmit({ rating, tried_cue: showCueQuestion ? tried : null });
      setSent(true);
    } catch {
      setError("Couldn't save your feedback. Please try again.");
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-5 p-5">
      <fieldset role="radiogroup" aria-label="How helpful was this feedback?">
        <legend className="field-label">How helpful was this feedback?</legend>
        <div className="mt-2.5 grid grid-cols-5 gap-2">
          {[1, 2, 3, 4, 5].map((n) => (
            <label key={n} className="tile justify-center px-2 py-2.5 tabular-nums has-[:checked]:border-ink has-[:checked]:bg-ink has-[:checked]:text-white">
              <input type="radio" name="rating" value={String(n)} checked={rating === n} onChange={() => setRating(n)} />
              {n}
            </label>
          ))}
        </div>
      </fieldset>
      {showCueQuestion && (
        <fieldset role="radiogroup" aria-label="Did you try the cue?">
          <legend className="field-label">Did you try the cue?</legend>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {TRIED.map((t) => (
              <label key={t.value} className="tile px-3 py-2 has-[:checked]:border-ink has-[:checked]:bg-ink has-[:checked]:text-white">
                <input type="radio" name="tried_cue" value={t.value} checked={tried === t.value} onChange={() => setTried(t.value)} />
                {t.label}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <button type="submit" disabled={rating === null && (!showCueQuestion || tried === null)}
        className="btn btn-primary">
        {initial ? "Update feedback" : "Send feedback"}
      </button>
      {sent && <p className="alert-ok">Thanks for the feedback!</p>}
      {error && <p role="alert" className="alert-error">{error}</p>}
    </form>
  );
}
