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
import type { AnalysisResult, FaultView, FeedbackAnswer, TriedCue } from "@/lib/types";

type Props = {
  result: AnalysisResult;
  onFeedback: (answer: FeedbackAnswer) => Promise<void>;
  onPreviousCueAnswer?: (analysisId: string, tried: TriedCue) => Promise<void>;
  onRetry?: () => Promise<void>;
};

function FailedAnalysis({ onRetry }: { onRetry?: () => Promise<void> }) {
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
    <div role="alert" className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-5 text-red-800">
      <p>Something went wrong analyzing this video.</p>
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

function SafetyLabel() {
  return <span className="badge bg-red-500 text-white shadow-sm">Safety issue</span>;
}

function TopFix({ fix, cue }: { fix: FaultView; cue: string | null }) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="hero-card space-y-4">
      <div className="relative flex items-center gap-2">
        <h2 id={titleId} aria-label="Top fix" className="eyebrow text-volt-400">Top correction</h2>
        {fix.safety && <SafetyLabel />}
      </div>
      <p className="relative text-2xl leading-tight font-semibold tracking-tight">{fix.title}</p>
      {fix.observation && <section aria-label="Set feedback" className="relative space-y-1.5 text-zinc-300">
        <h3 className="eyebrow text-zinc-400">What we observed</h3>
        <p className="text-[0.95rem] leading-relaxed text-zinc-100">{fix.observation}</p>
        <p className="flex flex-wrap items-center gap-1.5 text-xs text-zinc-400">Affected reps {fix.reps.map((rep) => <span key={rep} className="badge bg-white/10 text-white tabular-nums">{rep}</span>)}</p>
        <FaultEvidence evidence={fix.evidence} />
      </section>}
      {!!fix.corrections?.length && <div className="relative space-y-1.5">
        <h3 className="eyebrow text-zinc-400">What to change</h3>
        {fix.corrections.map((item) => <p key={item} className="flex gap-2.5 text-sm leading-relaxed text-zinc-200"><span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-volt-400" />{item}</p>)}
      </div>}
      {cue && (
        <div className="relative rounded-2xl bg-volt-400 px-4 py-3 text-ink shadow-[0_10px_30px_-12px_rgb(200_245_59/0.8)]">
          <h3 className="eyebrow text-ink/60">Next-set cue</h3>
          <p className="mt-0.5 text-base font-semibold" aria-label="Cue for your next set">{cue}</p>
        </div>
      )}
      {!fix.observation && <div className="relative text-zinc-300"><FaultEvidence evidence={fix.evidence} /></div>}
    </section>
  );
}

export function ResultsView({ result, onFeedback, onPreviousCueAnswer, onRetry }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);

  if (result.status === "queued" || result.status === "processing") {
    return <AnalysisProgress stage={result.processing_stage} />;
  }
  if (result.status === "failed") {
    return <FailedAnalysis onRetry={onRetry} />;
  }

  function seek(seconds: number, play: boolean) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = seconds;
    video.scrollIntoView?.({ behavior: "smooth", block: "center" });
    if (play) video.play()?.catch(() => {});
  }

  const unanalyzable = result.final_status === "unanalyzable";
  return (
    <div className="space-y-6">
      <header className="space-y-1.5">
        <h1 className="page-title">{result.lift_label}</h1>
        {!unanalyzable && result.rep_count !== null && <p className="badge bg-ink text-white tabular-nums">{result.rep_count} reps</p>}
        {!unanalyzable && result.measurement_quality && <p className="text-xs text-zinc-500">Rep count and form measurements are estimates from video pose tracking.</p>}
        {!unanalyzable && result.measurement_quality?.notes.map((note) => <p key={note} className="alert-warn">{note}</p>)}
      </header>

      {result.professional_message && (
        <aside role="note" aria-label="See a professional" className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          {result.professional_message}
        </aside>
      )}

      {unanalyzable && (
        <section className="card space-y-3 p-5">
          <h2 className="section-title">{result.unanalyzable_reason}</h2>
          <p className="muted">Check the filming tips and record the set again.</p>
          <Link href={`/upload?lift=${result.lift}&guide=1`}
            className="btn btn-primary">Refilm</Link>
        </section>
      )}

      {result.fallback_note && <p className="panel p-4 text-sm">{result.fallback_note}</p>}

      {result.previous_cue_prompt && (
        <PreviousCuePrompt prompt={result.previous_cue_prompt} onAnswer={onPreviousCueAnswer ?? (async () => {})} />
      )}

      {result.top_fix && <TopFix fix={result.top_fix} cue={result.cue} />}
      {result.no_major_issues && (
        <div className="rounded-2xl border border-volt-400/60 bg-volt-200/50 p-5 text-ink">
          <p className="text-lg font-semibold tracking-tight">No major issues found</p>
          <p className="text-sm text-zinc-700">The checks this video supported found no faults.</p>
          {result.not_measured.length > 0 && (
            <p className="mt-1 text-sm text-zinc-700">
              {result.not_measured.length === 1
                ? "1 check couldn't be run from this video, so it isn't covered."
                : `${result.not_measured.length} checks couldn't be run from this video, so they aren't covered.`}
              {" "}See &quot;Not measured&quot; below.
            </p>
          )}
        </div>
      )}
      {result.video_url && !unanalyzable && (
        <div className="space-y-2">
          {result.analysis_range && <p className="muted">Analyzed {result.analysis_range.start_time.toFixed(1)}–{result.analysis_range.end_time.toFixed(1)}s. Feedback times refer to your full video.</p>}
          <PoseVideo videoRef={videoRef} src={result.video_url} overlay={result.pose_overlay}
            startTime={result.analysis_range?.start_time} />
        </div>
      )}
      <FeedbackDetails result={result} />
      {result.annotated_frame && <AnnotatedFrame frame={result.annotated_frame} onPlayFrom={(t) => seek(t, true)} />}
      {result.rep_breakdown && <RepBreakdown breakdown={result.rep_breakdown} onSeek={(t) => seek(t, false)} />}
      <NotMeasured items={result.not_measured} />
      {!unanalyzable && <Link href="/history" className="btn btn-secondary btn-sm">Compare with a past upload (optional)</Link>}

      <FeedbackForm initial={result.feedback} onSubmit={onFeedback} showCueQuestion={Boolean(result.cue)} />
    </div>
  );
}
