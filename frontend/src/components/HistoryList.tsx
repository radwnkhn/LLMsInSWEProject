"use client";

import Link from "next/link";
import { useState } from "react";

import { DeleteUploadButton } from "@/components/DeleteUploadButton";

import { formatDate } from "@/lib/format";
import { LIFTS } from "@/lib/lifts";
import type { HistoryItem } from "@/lib/types";

function isComparable(item: HistoryItem) {
  return item.status === "done" && Boolean(item.final_status) && item.final_status !== "unanalyzable";
}

const ANALYSIS_STATUS_STYLE = {
  passed_first_try: "status-success",
  passed_after_retry: "status-success",
  fallback: "status-limited",
  unanalyzable: "status-limited",
} satisfies Record<NonNullable<HistoryItem["final_status"]>, string>;

function statusStyle(item: HistoryItem) {
  if (item.status === "done" && item.final_status) return ANALYSIS_STATUS_STYLE[item.final_status];
  if (item.status === "failed") return "status-error";
  return "border-transparent bg-black/[0.05] text-zinc-700";
}

export function HistoryList({ items, onDelete }: { items: HistoryItem[]; onDelete?: (uploadId: string) => Promise<void> }) {
  const [lift, setLift] = useState("all");
  const [comparing, setComparing] = useState(false);
  const [selection, setSelected] = useState<string[]>([]);
  const selected = selection.filter((id) => items.some((item) => item.analysis_id === id));
  const first = items.find((item) => item.analysis_id === selected[0]);
  const shown = lift === "all" ? items : items.filter((i) => i.lift === lift);
  const comparisonAvailable = shown.filter(isComparable).length > 1;

  function toggle(id: string) {
    setSelected(selected.includes(id) ? selected.filter((value) => value !== id) : [...selected, id]);
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
      <label className="flex items-center gap-2.5 text-sm font-medium text-zinc-700">
        Lift
        <select value={lift} onChange={(e) => { setLift(e.target.value); setSelected([]); setComparing(false); }} className="field py-1.5">
          <option value="all">All</option>
          {LIFTS.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
        </select>
      </label>
      {(comparing || comparisonAvailable) && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => { setComparing(!comparing); setSelected([]); }}
            className="btn btn-secondary">
            {comparing ? "Cancel comparison" : "Compare uploads"}
          </button>
          {/* Next to the toggle, so the lifter can pick two uploads and compare without scrolling to the bottom. */}
          {comparing && (selected.length === 2 ? (
            <Link href={`/compare?first=${encodeURIComponent(selected[0])}&second=${encodeURIComponent(selected[1])}`}
              className="btn btn-primary">
              Compare selected uploads
            </Link>
          ) : (
            <button type="button" disabled className="btn btn-primary opacity-40">
              Compare selected uploads
            </button>
          ))}
        </div>
      )}
      </div>
      {comparing && <p className="muted">Select two completed uploads of the same lift to compare.</p>}
      {shown.length === 0 && <p className="muted">{items.length ? "No uploads yet for this lift." : "No uploads yet."}</p>}
      <ul className="history-feed empty:hidden">
        {shown.map((i) => (
          <li key={i.analysis_id} data-lift={i.lift} className="history-entry">
            <Link href={`/results/${encodeURIComponent(i.analysis_id)}`} className="history-entry-link">
              <span className="grid min-w-0 gap-1">
                <span className="flex flex-wrap items-center gap-2 text-xs text-zinc-600">
                  <span>{formatDate(i.created_at)}</span>
                  <span className={`badge ${statusStyle(i)}`}>{i.status_label}</span>
                </span>
                <strong className="text-xl tracking-tight text-ink sm:text-2xl">{i.lift_label}</strong>
                {i.top_fix_title && <span className="text-sm text-zinc-700">{i.top_fix_title}</span>}
                <span className="mt-1 inline-flex items-center gap-1 text-sm font-semibold text-forest">
                  {i.status === "queued" || i.status === "processing" ? "View progress" : i.status === "failed" ? "View analysis" : "View feedback"}
                  <span aria-hidden="true">↗</span>
                </span>
              </span>
              {i.rep_count !== null && isComparable(i) && (
                <span className="flex items-baseline gap-1 rounded-lg bg-[var(--lift-tint)] px-2.5 py-2 text-xs font-semibold text-forest">
                  <strong className="text-2xl leading-none tracking-tight tabular-nums">{i.rep_count}</strong>{" "}reps
                </span>
              )}
            </Link>
            <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-2 empty:hidden sm:px-5">
            {comparing && <label className="flex w-fit items-center gap-2 text-sm text-zinc-700">
              <input type="checkbox" checked={selected.includes(i.analysis_id)} onChange={() => toggle(i.analysis_id)}
                aria-label={`Select ${i.lift_label} upload from ${formatDate(i.created_at)} for comparison`}
                disabled={!isComparable(i)
                  || (!selected.includes(i.analysis_id) && (selected.length === 2 || Boolean(first && first.lift !== i.lift)))}
                className="disabled:opacity-40" />
              Compare this upload
            </label>}
            {i.upload_id && onDelete && <DeleteUploadButton uploadId={i.upload_id} onDelete={onDelete} />}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
