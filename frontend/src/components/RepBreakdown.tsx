"use client";

import { useId } from "react";

import { formatTime } from "@/lib/format";
import type { RepBreakdownData } from "@/lib/types";

export function RepBreakdown({ breakdown, onSeek }: { breakdown: RepBreakdownData; onSeek: (seconds: number) => void }) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="space-y-3">
      <h2 id={titleId} className="section-title">Rep by rep</h2>
      {breakdown.fatigue_note && <p className="alert-warn">{breakdown.fatigue_note}</p>}
      <ol className="card divide-y divide-black/[0.05] overflow-hidden">
        {breakdown.rows.map((row) => (
          <li key={row.rep} aria-label={`Rep ${row.rep}`}>
            <button type="button" data-rep-start={row.start_time} onClick={() => onSeek(row.start_time)}
              className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left text-sm transition hover:bg-black/[0.03]">
              <span className="font-medium">Rep {row.rep} <span className="font-normal text-zinc-400 tabular-nums">{formatTime(row.start_time)}</span></span>
              <span className="flex flex-col items-end gap-1 text-right">
                {row.clean
                  ? <span className="badge bg-volt-200 text-volt-700">Clean</span>
                  : row.faults.map((f) => <span key={f} className="badge bg-red-50 text-red-700">{f}</span>)}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
