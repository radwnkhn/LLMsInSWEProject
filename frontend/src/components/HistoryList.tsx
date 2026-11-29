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
        <button type="button" onClick={() => { setComparing(!comparing); setSelected([]); }}
          className="btn btn-secondary">
          {comparing ? "Cancel comparison" : "Compare uploads"}
        </button>
      )}
      </div>
      {items.length > 0 && <p className="muted">Open an upload to view its feedback. Comparing sets is optional.</p>}
      {comparing && <p className="muted">Select two completed uploads of the same lift to compare.</p>}
      {shown.length === 0 && <p className="muted">{items.length ? "No uploads yet for this lift." : "No uploads yet."}</p>}
      <ul className="space-y-3 empty:hidden">
        {shown.map((i) => (
          <li key={i.analysis_id} className="card card-hover overflow-hidden">
            <Link href={`/results/${i.analysis_id}`} className="block space-y-1 px-4 pt-4 pb-3">
              <span className="flex items-center justify-between gap-2 text-xs text-zinc-500">
                <span>{formatDate(i.created_at)}</span>
                <span className="badge bg-black/[0.05] text-zinc-700">{i.status_label}</span>
              </span>
              <span className="block text-base font-semibold tracking-tight text-ink">{`${i.lift_label} · ${i.rep_count ?? "–"} reps`}</span>
              {i.top_fix_title && <span className="block text-sm text-zinc-600">{i.top_fix_title}</span>}
              <span className="mt-1.5 inline-flex items-center gap-1 text-sm font-semibold text-ink">
                {i.status === "queued" || i.status === "processing" ? "View progress" : i.status === "failed" ? "View analysis" : "View feedback"}
                <span aria-hidden="true">→</span>
              </span>
            </Link>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-black/[0.05] bg-zinc-50/60 px-4 py-2 empty:hidden">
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
      {comparing && (selected.length === 2 ? (
        <Link href={`/compare?first=${encodeURIComponent(selected[0])}&second=${encodeURIComponent(selected[1])}`}
          className="btn btn-primary btn-lg w-full">
          Compare selected uploads
        </Link>
      ) : (
        <button type="button" disabled className="btn btn-primary btn-lg w-full opacity-40">
          Compare selected uploads
        </button>
      ))}
    </div>
  );
}
