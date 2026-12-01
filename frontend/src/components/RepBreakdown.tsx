"use client";

import { useId } from "react";

import { formatTime } from "@/lib/format";
import type { RepBreakdownData } from "@/lib/types";

export function RepBreakdown({ breakdown, activeRep, onSeek }: {
  breakdown: RepBreakdownData; activeRep?: number | null; onSeek: (seconds: number) => void;
}) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="space-y-3">
      <h2 id={titleId} className="section-title">Rep by rep</h2>
      {breakdown.fatigue_note && <p className="alert-warn">{breakdown.fatigue_note}</p>}
      <ol className="rep-track">
        {breakdown.rows.map((row) => (
          <li key={row.rep} aria-label={`Rep ${row.rep}`}>
            <button type="button" data-rep-start={row.start_time} data-finding={!row.clean}
              aria-pressed={activeRep === row.rep} onClick={() => onSeek(row.start_time)}>
              <span className="font-bold">Rep {row.rep}</span>
              <span className="text-xs text-zinc-600 tabular-nums">{formatTime(row.start_time)}</span>
              <span className="mt-0.5 flex flex-col items-start gap-1">
                {row.clean
                  ? <span className="text-xs font-medium text-emerald-900">Clean</span>
                  : row.faults.map((f) => <span key={f} className="text-xs font-medium text-amber-950">{f}</span>)}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
