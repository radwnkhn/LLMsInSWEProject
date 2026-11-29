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
    <div role="alert" className="space-y-2 rounded-xl bg-red-50 p-4 text-red-800">
      <p>Something went wrong analyzing this video.</p>
      {error && <p>{error}</p>}
      {onRetry ? (
        <button type="button" disabled={retrying} onClick={() => void retry()}
          className="rounded-lg bg-red-800 px-4 py-2 font-semibold text-white disabled:opacity-40">
          {retrying ? "Retrying…" : "Retry"}
        </button>
      ) : <Link href="/upload" className="font-semibold underline">Upload again</Link>}
    </div>
  );
}

function SafetyLabel() {
  return <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Safety issue</span>;
}

function TopFix({ fix, cue }: { fix: FaultView; cue: string | null }) {
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="space-y-2 rounded-xl border-2 border-zinc-900 p-4">
      <div className="flex items-center gap-2">
        <h2 id={titleId} aria-label="Top fix" className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Top correction</h2>
        {fix.safety && <SafetyLabel />}
      </div>
      <p className="text-xl font-bold">{fix.title}</p>
      {fix.observation && <section aria-label="Set feedback">
        <h3 className="text-sm font-semibold">What we observed</h3>
        <p className="text-sm text-zinc-700">{fix.observation}</p>
        <p className="text-sm text-zinc-600">Affected reps {fix.reps.join(", ")}</p>
        <FaultEvidence evidence={fix.evidence} />
      </section>}
      {!!fix.corrections?.length && <div>
        <h3 className="text-sm font-semibold">What to change</h3>
        {fix.corrections.map((item) => <p key={item} className="text-sm text-zinc-700">{item}</p>)}
      </div>}
      {cue && (
        <div className="rounded-lg bg-zinc-900 px-3 py-2 text-white">
          <h3 className="text-sm font-semibold">Next-set cue</h3>
          <p className="font-medium" aria-label="Cue for your next set">{cue}</p>
        </div>
      )}
      {!fix.observation && <FaultEvidence evidence={fix.evidence} />}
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
      <header>
        <h1 className="text-2xl font-bold">{result.lift_label}</h1>
        {!unanalyzable && result.rep_count !== null && <p className="text-sm text-zinc-600">{result.rep_count} reps</p>}
        {!unanalyzable && result.measurement_quality && <p className="text-xs text-zinc-500">Rep count and form measurements are estimates from video pose tracking.</p>}
        {!unanalyzable && result.measurement_quality?.notes.map((note) => <p key={note} className="text-sm text-amber-800">{note}</p>)}
      </header>

      {result.professional_message && (
        <aside role="note" aria-label="See a professional" className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">
          {result.professional_message}
        </aside>
      )}

      {unanalyzable && (
        <section className="space-y-3 rounded-xl bg-zinc-100 p-4">
          <h2 className="text-lg font-semibold">{result.unanalyzable_reason}</h2>
          <p className="text-sm text-zinc-700">Check the filming tips and record the set again.</p>
          <Link href={`/upload?lift=${result.lift}&guide=1`}
            className="inline-block rounded-lg bg-zinc-900 px-4 py-2 font-semibold text-white">Refilm</Link>
        </section>
      )}

      {result.fallback_note && <p className="rounded-xl bg-zinc-100 p-4 text-sm">{result.fallback_note}</p>}

      {result.previous_cue_prompt && (
        <PreviousCuePrompt prompt={result.previous_cue_prompt} onAnswer={onPreviousCueAnswer ?? (async () => {})} />
      )}

      {result.top_fix && <TopFix fix={result.top_fix} cue={result.cue} />}
      {result.no_major_issues && (
        <div className="rounded-xl bg-emerald-50 p-4 text-emerald-800">
          <p className="font-semibold">No major issues found</p>
          <p className="text-sm">The checks this video supported found no faults.</p>
          {result.not_measured.length > 0 && (
            <p className="mt-1 text-sm">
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
          {result.analysis_range && <p className="text-sm text-zinc-600">Analyzed {result.analysis_range.start_time.toFixed(1)}–{result.analysis_range.end_time.toFixed(1)}s. Feedback times refer to your full video.</p>}
          <PoseVideo videoRef={videoRef} src={result.video_url} overlay={result.pose_overlay}
            startTime={result.analysis_range?.start_time} />
        </div>
      )}
      <FeedbackDetails result={result} />
      {result.annotated_frame && <AnnotatedFrame frame={result.annotated_frame} onPlayFrom={(t) => seek(t, true)} />}
      {result.rep_breakdown && <RepBreakdown breakdown={result.rep_breakdown} onSeek={(t) => seek(t, false)} />}
      <NotMeasured items={result.not_measured} />
      {!unanalyzable && <Link href="/history" className="inline-block text-sm font-medium underline">Compare with a past upload (optional)</Link>}

      <FeedbackForm initial={result.feedback} onSubmit={onFeedback} showCueQuestion={Boolean(result.cue)} />
    </div>
  );
}
