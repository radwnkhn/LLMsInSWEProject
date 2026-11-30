"use client";

import { FILMING_GUIDES } from "@/lib/filming";
import { LIFTS } from "@/lib/lifts";
import type { Lift } from "@/lib/types";

export function LiftPicker({ value, onChange }: { value: Lift | null; onChange: (lift: Lift) => void }) {
  return (
    <fieldset className="min-w-0">
      <legend className="training-label">Which lift?</legend>
      <div className="lift-grid">
        {LIFTS.map((l) => (
          <label key={l.id} className="lift-tile" data-lift={l.id}>
            <input type="radio" name="lift" value={l.id} checked={value === l.id} onChange={() => onChange(l.id)} />
            {FILMING_GUIDES[l.id]?.image && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={FILMING_GUIDES[l.id].image} alt="" width="320" height="200" />
            )}
            <span>{l.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
