"use client";

import { LIFTS } from "@/lib/lifts";
import type { Lift } from "@/lib/types";

export function LiftPicker({ value, onChange }: { value: Lift | null; onChange: (lift: Lift) => void }) {
  return (
    <fieldset>
      <legend className="eyebrow mb-3">Which lift?</legend>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
        {LIFTS.map((l) => (
          <label key={l.id} className={`tile ${value === l.id ? "tile-active" : ""}`}>
            <input type="radio" name="lift" value={l.id} checked={value === l.id} onChange={() => onChange(l.id)} />
            {l.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
