"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";
import { FILMING_GUIDES } from "@/lib/filming";
import { formatDate } from "@/lib/format";
import { clearSession, getToken } from "@/lib/session";
import type { HistoryItem } from "@/lib/types";

type HistoryState = { status: "loading" | "error" } | { status: "ready"; items: HistoryItem[] };

function latestByUpload(items: HistoryItem[]) {
  const seen = new Set<string>();
  return items.filter((item) => {
    const id = item.upload_id ?? item.analysis_id;
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
}

function reportedReps(set: HistoryItem) {
  return set.status === "done" && set.final_status && set.final_status !== "unanalyzable" ? set.rep_count : null;
}

export default function DashboardPage() {
  const router = useRouter();
  const [history, setHistory] = useState<HistoryState>({ status: "loading" });
  const [request, setRequest] = useState(0);

  useEffect(() => {
    let active = true;
    api.history(getToken()).then(({ items }) => {
      if (active) setHistory({ status: "ready", items });
    }).catch((error: unknown) => {
      if (!active) return;
      if (error instanceof ApiError && error.status === 401) {
        clearSession();
        router.replace("/login?next=/dashboard");
      } else setHistory({ status: "error" });
    });
    return () => { active = false; };
  }, [request, router]);

  const sets = history.status === "ready" ? latestByUpload(history.items) : [];
  const repCounts = sets.map(reportedReps).filter((count): count is number => typeof count === "number");
  const totalReps = repCounts.reduce((total, count) => total + count, 0);

  return (
    <div className="training-page dashboard-page">
      <header className="dashboard-hero" data-has-totals={sets.length > 0}>
        <div className="dashboard-intro">
          <h1 className="display-title" aria-label="Training dashboard">Train with<br />a clear cue.</h1>
          <p>Review your lifts and take one correction into your next set.</p>
          <Link href="/upload" className="btn btn-primary btn-lg">New analysis <span aria-hidden="true">↗</span></Link>
        </div>
        {sets.length > 0 && (
          <div className="dashboard-summary">
            <h2 id="training-totals" className="training-label mb-0 text-forest">Training totals</h2>
            <dl className="training-totals" aria-labelledby="training-totals">
              <div><dt>Sets logged</dt><dd>{sets.length.toLocaleString()}</dd></div>
              {repCounts.length > 0 && <div><dt>Reps reported</dt><dd>{totalReps.toLocaleString()}</dd></div>}
              <div><dt>Different lifts</dt><dd>{new Set(sets.map((set) => set.lift)).size}</dd></div>
            </dl>
          </div>
        )}
      </header>

      {history.status === "loading" && <p role="status" className="muted">Loading your training history…</p>}
      {history.status === "error" && (
        <div role="alert" className="alert-error flex flex-wrap items-center justify-between gap-3">
          Couldn&apos;t load your training history.
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => {
            setHistory({ status: "loading" });
            setRequest((previous) => previous + 1);
          }}>Retry</button>
        </div>
      )}

      {history.status === "ready" && (
          <section aria-labelledby="recent-sets">
            <div className="training-section-heading">
              <h2 id="recent-sets">Recent sets</h2>
              {sets.length > 0 && <Link href="/history" className="link text-sm">View all <span aria-hidden="true">↗</span></Link>}
            </div>
            {sets.length ? (
              <ul className="recent-sets">
                {sets.slice(0, 3).map((set) => (
                  <li key={set.analysis_id} data-lift={set.lift}>
                    <Link href={`/results/${encodeURIComponent(set.analysis_id)}`} className="recent-set">
                      {FILMING_GUIDES[set.lift]?.image && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={FILMING_GUIDES[set.lift].image} alt="" width="320" height="200" loading="lazy" />
                      )}
                      <span className="recent-set-content">
                        <span className="flex flex-wrap gap-x-2 text-xs font-medium">{formatDate(set.created_at)} <span>· {set.status_label}</span></span>
                        <strong>{set.lift_label} <span aria-hidden="true">↗</span></strong>
                        {reportedReps(set) !== null && <span className="text-sm">{set.rep_count} reps</span>}
                        {set.top_fix_title && <span className="recent-set-finding">{set.top_fix_title}</span>}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : <p className="muted">Your first analyzed set will appear here.</p>}
          </section>
      )}
    </div>
  );
}
