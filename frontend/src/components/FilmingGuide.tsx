"use client";

import { useId } from "react";

import { FILMING_GUIDES } from "@/lib/filming";
import { liftLabel } from "@/lib/lifts";
import type { Lift } from "@/lib/types";

export function FilmingGuide({ lift, onClose }: { lift: Lift; onClose: () => void }) {
  const titleId = useId();
  const guide = FILMING_GUIDES[lift];
  return (
    <div role="dialog" aria-modal="true" aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink/50 p-3 backdrop-blur-sm sm:items-center">
      <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-3xl bg-white p-6 text-zinc-900 shadow-2xl ring-1 ring-black/5">
        <h2 id={titleId} className="section-title">Filming tips: {liftLabel(lift)}</h2>
        <figure className="mt-4 space-y-3">
          {guide.image && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={guide.image} alt={guide.imageAlt ?? ""} className="h-auto w-full rounded-2xl border border-black/[0.06]" />
          )}
          <figcaption className="flex flex-wrap justify-center gap-1.5">
            {guide.caption.split(" · ").map((part) => (
              <span key={part} className="badge bg-zinc-100 font-medium text-zinc-600">{part.charAt(0).toUpperCase() + part.slice(1)}</span>
            ))}
          </figcaption>
        </figure>
        <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-zinc-700 marker:text-volt-500">
          {guide.tips.map((tip) => <li key={tip}>{tip}</li>)}
        </ul>
        <button type="button" onClick={onClose}
          className="btn btn-primary btn-lg mt-5 w-full">Got it</button>
      </div>
    </div>
  );
}
