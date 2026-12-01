"use client";

import { useEffect, useId, useRef } from "react";

import { FILMING_GUIDES } from "@/lib/filming";
import { liftLabel } from "@/lib/lifts";
import type { Lift } from "@/lib/types";

export function FilmingGuide({ lift, onClose }: { lift: Lift; onClose: () => void }) {
  const titleId = useId();
  const guide = FILMING_GUIDES[lift];
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const previous = document.activeElement;
    confirmRef.current?.focus();
    return () => { if (previous instanceof HTMLElement) previous.focus(); };
  }, []);
  return (
    <div role="dialog" aria-modal="true" aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex items-end justify-center bg-ink/65 p-3 sm:items-center"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
        if (event.key === "Tab") event.preventDefault();
      }}>
      <div className="max-h-[92dvh] w-full max-w-md overflow-y-auto rounded-2xl bg-canvas p-6 text-zinc-900 shadow-2xl">
        <h2 id={titleId} className="section-title">Filming tips: {liftLabel(lift)}</h2>
        <figure className="mt-4 space-y-3">
          {guide.image && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={guide.image} alt={guide.imageAlt ?? ""} className="h-auto w-full rounded-xl" />
          )}
          <figcaption className="text-center text-sm font-medium text-zinc-700">{guide.caption}</figcaption>
        </figure>
        <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-zinc-700 marker:text-volt-500">
          {guide.tips.map((tip) => <li key={tip}>{tip}</li>)}
        </ul>
        <button ref={confirmRef} type="button" onClick={onClose}
          className="btn btn-primary btn-lg mt-5 w-full">Got it</button>
      </div>
    </div>
  );
}
