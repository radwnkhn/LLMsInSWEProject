import Link from "next/link";

import { formatDate } from "@/lib/format";
import type { AnalysisComparison, AnalysisResult } from "@/lib/types";

const MESSAGES = {
  still_present: "Still present in the newer upload",
  not_detected: "Not detected in the newer upload",
  not_measured: "Not measurable in the newer upload",
  no_previous_fault: "No top fault was reported in the earlier upload",
  unavailable: "The earlier upload has measurements only, so there is no validated top fault to compare.",
};

function UploadCard({ result, earlier }: { result: AnalysisResult; earlier: boolean }) {
  const label = earlier ? "Earlier" : "Newer";
  return (
    <section aria-label={`${label} upload`} className={`compare-set ${earlier ? "bg-mist" : "bg-sage"}`}>
      <h2 className="training-label mb-0">{label} upload</h2>
      <p className="text-xs text-zinc-500">{formatDate(result.created_at)} · {result.camera_angle ?? "Unknown"} view</p>
      {result.rep_count !== null && <p className="text-2xl font-bold tracking-tight tabular-nums sm:text-4xl">{result.rep_count} reps</p>}
      {result.video_url && <video aria-label={`${label} video`} src={result.video_url} controls playsInline preload="metadata"
        className="aspect-video w-full min-w-0 rounded-xl bg-black ring-1 ring-black/10" />}
      <Link href={`/results/${encodeURIComponent(result.analysis_id)}`} className="link inline-block text-sm">Full result</Link>
    </section>
  );
}

function valueLabel(value: number | null, unit: string) {
  if (value === null) return "Not measured";
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 3 })}${unit === "°" ? "°" : ""}`;
}

function MetricBar({ value, low, high, earlier }: { value: number; low: number; high: number; earlier?: boolean }) {
  const scale = high - low || 1;
  const start = (Math.min(value, 0) - low) / scale * 100;
  return (
    <div className="metric-plot" aria-hidden="true">
      <i className={earlier ? "bg-[#466783]" : "bg-[#3a674a]"} style={{
        insetInlineStart: `${start}%`, width: `${Math.abs(value) / scale * 100}%`,
      }} />
    </div>
  );
}

export function ComparisonView({ comparison }: { comparison: AnalysisComparison }) {
  const { older, newer, metrics, fault_comparison: fault } = comparison;
  const comparableView = Boolean(older.camera_angle && older.camera_angle === newer.camera_angle);
  return (
    <div className="training-page">
      <header className="training-masthead">
        <Link href="/history" className="text-sm text-zinc-500 underline">Back to history</Link>
        <h1 className="display-title">Compare {older.lift_label} uploads</h1>
      </header>
      <div className="grid grid-cols-2 gap-3">
        <UploadCard result={older} earlier />
        <UploadCard result={newer} earlier={false} />
      </div>
      <section aria-label="Earlier top fix" className="coaching-panel space-y-2">
        <h2 className="eyebrow text-[#ffbfa5]">Earlier top fix</h2>
        {fault.title && <p className="relative text-xl font-semibold tracking-tight">{fault.title}</p>}
        <p>{MESSAGES[fault.status]}</p>
        {fault.newer_reps.length > 0 && <p className="text-sm text-zinc-300">Reps {fault.newer_reps.join(", ")}</p>}
        {fault.status === "not_measured" && <p className="text-sm text-zinc-400">The camera angle, visibility or missing measurements prevent a reliable comparison.</p>}
      </section>
      {older.camera_angle !== newer.camera_angle && <p role="note" className="alert-limited">
        These uploads use different camera angles. Interpret changes in measurements with that in mind.
      </p>}
      <section className="space-y-3">
        <h2 className="section-title">Key measurements</h2>
        <p className="muted">Values describe the reps measured in each set. {comparableView && "The two bars for each measurement share a scale."}</p>
        <div className="measurement-scroll"><table aria-label="Key measurements" className="w-full table-fixed text-sm">
          <thead><tr className="border-b border-black/[0.06] bg-zinc-50/80 text-xs tracking-wide text-zinc-500 uppercase">
            <th scope="col" className="w-[44%] px-4 py-2.5 text-left">Measurement</th>
            <th scope="col" className="px-2 py-2.5 text-right sm:px-4">Earlier</th>
            <th scope="col" className="px-2 py-2.5 text-right sm:px-4">Newer</th>
          </tr></thead>
          <tbody>{metrics.map((metric) => {
            const { older: earlierValue, newer: laterValue } = metric;
            const showBars = comparableView && earlierValue !== null && laterValue !== null;
            const low = Math.min(0, earlierValue ?? 0, laterValue ?? 0);
            const high = Math.max(0, earlierValue ?? 0, laterValue ?? 0);
            return (
              <tr key={metric.metric} className="border-b border-black/[0.08] last:border-0">
                <th scope="row" className="px-4 py-3 text-left font-medium">
                  {metric.label}
                  <span className="block text-xs font-normal text-zinc-600">{metric.aggregation}{metric.unit && ` · ${metric.unit}`}</span>
                </th>
                <td className="break-words px-2 py-3 text-right tabular-nums sm:px-4">
                  {valueLabel(earlierValue, metric.unit)}
                  {showBars && <MetricBar value={earlierValue} low={low} high={high} earlier />}
                </td>
                <td className="break-words px-2 py-3 text-right font-semibold tabular-nums sm:px-4">
                  {valueLabel(laterValue, metric.unit)}
                  {showBars && <MetricBar value={laterValue} low={low} high={high} />}
                </td>
              </tr>
            );
          })}</tbody>
        </table></div>
      </section>
    </div>
  );
}
