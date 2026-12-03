"use client";

import Link from "next/link";
import { useId, useRef, useState } from "react";

import { AnnotatedFrame } from "@/components/AnnotatedFrame";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { FeedbackForm } from "@/components/FeedbackForm";
import { FeedbackDetails, FaultEvidence } from "@/components/FeedbackDetails";
import { NotMeasured } from "@/components/NotMeasured";
import { PreviousCuePrompt } from "@/components/PreviousCuePrompt";
import { PoseVideo } from "@/components/PoseVideo";
import { RepBreakdown } from "@/components/RepBreakdown";
import { formatDate } from "@/lib/format";
import type { AnalysisResult, FaultView, FeedbackAnswer, TriedCue } from "@/lib/types";

type Props = {
  result: AnalysisResult;
  onFeedback: (answer: FeedbackAnswer) => Promise<void>;
  onPreviousCueAnswer?: (analysisId: string, tried: TriedCue) => Promise<void>;
  onRetry?: () => Promise<void>;
};

function FailedAnalysis({ message, onRetry }: { message?: string | null; onRetry?: () => Promise<void> }) {
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function retry() {
    if (!onRetry || retrying) return;
    setRetrying(true);
    setError(null);
    try {
      await onRetry();
    } catch {
      setError("Couldn't restart this analysis. Check your connection and try again.");
    } finally {
      setRetrying(false);
    }
  }

  return (
    <div role="alert" className="alert-error space-y-3 p-5">
      <p>{message ?? "Something went wrong analyzing this video."}</p>
      {error && <p>{error}</p>}
      {onRetry ? (
        <button type="button" disabled={retrying} onClick={() => void retry()}
          className="btn btn-danger">
          {retrying ? "Retrying…" : "Retry"}
        </button>
      ) : <Link href="/upload" className="font-semibold underline">Upload again</Link>}
    </div>
  );
}

function TopFix({ fix, cue, watchRep }: {
  fix: FaultView; cue: string | null; watchRep?: { rep: number; play: () => void };
}) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="coaching-panel">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={titleId} aria-label="Top fix" className="training-label mb-0 text-[#ffbfa5]">Top correction</h2>
        {fix.safety && <span className="badge status-safety">Safety issue</span>}
      </div>
      <p className="finding-title">{fix.title}</p>
      {fix.observation && <section aria-label="Set feedback" className="relative space-y-1.5 text-zinc-300">
        <h3 className="eyebrow text-zinc-400">What we observed</h3>
        <p className="text-[0.95rem] leading-relaxed text-zinc-100">{fix.observation}</p>
        <p className="text-xs text-zinc-300">Affected reps <span className="font-semibold tabular-nums text-white">{fix.reps.join(", ")}</span></p>
        <FaultEvidence evidence={fix.evidence} />
      </section>}
      {!!fix.corrections?.length && <div className="relative space-y-1.5">
        <h3 className="eyebrow text-zinc-400">What to change</h3>
        {fix.corrections.map((item) => <p key={item} className="flex gap-2.5 text-sm leading-relaxed text-zinc-200"><span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-volt-400" />{item}</p>)}
      </div>}
      {cue && (
        <div className="coaching-cue">
          <h3 className="eyebrow text-volt-200">Next-set cue</h3>
          <p className="text-lg leading-snug font-semibold" aria-label="Cue for your next set">{cue}</p>
        </div>
      )}
      {!fix.observation && <div className="relative text-zinc-300"><FaultEvidence evidence={fix.evidence} /></div>}
      {watchRep && <button type="button" className="btn btn-primary" onClick={watchRep.play}>
        Watch rep {watchRep.rep} <span aria-hidden="true">▶</span>
      </button>}
    </section>
  );
}

export function ResultsView({ result, onFeedback, onPreviousCueAnswer, onRetry }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [activeRep, setActiveRep] = useState<number | null>(null);

  if (result.status === "queued" || result.status === "processing") {
    return <div className="training-page mx-auto max-w-3xl pt-8"><AnalysisProgress stage={result.processing_stage} /></div>;
  }
  if (result.status === "failed") {
    return result.requires_reupload ? <FailedAnalysis message={result.error} /> : <FailedAnalysis onRetry={onRetry} />;
  }

  function updateActiveRep(seconds: number) {
    const row = result.rep_breakdown?.rows.find((rep) => seconds >= rep.start_time && seconds < rep.end_time);
    setActiveRep(row?.rep ?? null);
  }

  function seek(seconds: number, play: boolean) {
    updateActiveRep(seconds);
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = seconds;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    video.scrollIntoView?.({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
    if (play) video.play()?.catch(() => {});
  }

  const unanalyzable = result.final_status === "unanalyzable";
  const showVideo = Boolean(result.video_url && !unanalyzable);
  const hasCoaching = Boolean(result.top_fix || result.no_major_issues || result.previous_cue_prompt);
  const hasEvidence = Boolean(showVideo || result.annotated_frame || result.rep_breakdown);
  const citedRep = result.annotated_frame?.rep ?? result.top_fix?.evidence?.rep ?? result.top_fix?.reps[0];
  const citedStart = result.annotated_frame?.rep_start_time
    ?? result.rep_breakdown?.rows.find((row) => row.rep === citedRep)?.start_time;
  return (
    <div className="training-page">
      <header className="results-header">
        <div className="min-w-0 space-y-2.5">
          <p className="text-sm font-medium text-zinc-600">{formatDate(result.created_at)}{result.camera_angle && ` · ${result.camera_angle} view`}</p>
          <h1 className="display-title">{result.lift_label}</h1>
        </div>
        {!unanalyzable && result.rep_count !== null && <p className="rep-stat"><strong>{result.rep_count}</strong>{" "}<span>reps</span></p>}
        {!unanalyzable && result.measurement_quality && <p className="col-span-full text-sm text-zinc-600">Rep count and form measurements are estimates from video pose tracking.</p>}
        {!unanalyzable && <Link href="/history" className="btn btn-secondary btn-sm col-span-full justify-self-start">Compare with a past upload (optional)</Link>}
      </header>

      {!unanalyzable && result.measurement_quality?.notes.map((note) => <p key={note} className="alert-limited">{note}</p>)}
      {result.professional_message && (
        <aside role="note" aria-label="See a professional" className="alert-warn p-4">
          {result.professional_message}
        </aside>
      )}

      {unanalyzable && (
        <section className="card status-limited space-y-3 p-5">
          <h2 className="section-title text-inherit">{result.unanalyzable_reason}</h2>
          <p className="text-sm">Check the filming tips and record the set again.</p>
          <Link href={`/upload?lift=${result.lift}&guide=1`}
            className="btn btn-primary">Refilm</Link>
        </section>
      )}

      {result.fallback_note && <p className="alert-limited p-4">{result.fallback_note}</p>}

      {(hasCoaching || hasEvidence) && (
        <div className="results-layout" data-single={!(hasCoaching && hasEvidence)}>
          {hasCoaching && <div className="coaching-stack min-w-0 space-y-4">
            {result.previous_cue_prompt && (
              <PreviousCuePrompt prompt={result.previous_cue_prompt} onAnswer={onPreviousCueAnswer ?? (async () => {})} />
            )}
            {result.top_fix && <TopFix fix={result.top_fix} cue={result.cue}
              watchRep={showVideo && citedRep !== undefined && citedStart !== undefined
                ? { rep: citedRep, play: () => seek(citedStart, true) } : undefined} />}
            {result.no_major_issues && (
              <div className="status-success space-y-2 rounded-xl border p-5">
                <p className="text-xl font-bold tracking-tight">No major issues found</p>
                <p className="text-sm">The checks this video supported found no faults.</p>
                {result.not_measured.length > 0 && (
                  <p className="text-sm">
                    {result.not_measured.length === 1
                      ? "1 check couldn't be run from this video, so it isn't covered."
                      : `${result.not_measured.length} checks couldn't be run from this video, so they aren't covered.`}
                    {" "}See &quot;Not measured&quot; below.
                  </p>
                )}
              </div>
            )}
          </div>}
          {hasEvidence && <section className="evidence-stage" aria-label="Video and rep evidence">
            {showVideo && result.video_url && <>
              <PoseVideo videoRef={videoRef} src={result.video_url} overlay={result.pose_overlay}
                startTime={result.analysis_range?.start_time} endTime={result.analysis_range?.end_time} onTimeChange={updateActiveRep} />
              {result.analysis_range && <p className="muted">Analyzed {result.analysis_range.start_time.toFixed(1)}–{result.analysis_range.end_time.toFixed(1)}s. Feedback times refer to your full video.</p>}
            </>}
            {result.rep_breakdown && <RepBreakdown breakdown={result.rep_breakdown} activeRep={activeRep} onSeek={(time) => seek(time, false)} />}
            {result.annotated_frame && <AnnotatedFrame frame={result.annotated_frame} onPlayFrom={(time) => seek(time, true)} />}
          </section>}
        </div>
      )}
      <FeedbackDetails result={result} activeRep={activeRep} onWatchRep={showVideo ? (rep) => {
        const row = result.rep_breakdown?.rows.find((entry) => entry.rep === rep);
        if (row) seek(row.start_time, true);
      } : undefined} />
      <NotMeasured items={result.not_measured} />

      <FeedbackForm initial={result.feedback} onSubmit={onFeedback} showCueQuestion={Boolean(result.cue)} />
    </div>
  );
}
