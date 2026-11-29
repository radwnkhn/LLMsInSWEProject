import type { AnalysisResult, FaultView } from "@/lib/types";

const numbers = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
function measurement(value: number | null | undefined, unit: string) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not measured";
  return `${numbers.format(value)}${unit === "°" ? "°" : unit ? ` ${unit}` : ""}`;
}

export function FaultEvidence({ evidence }: { evidence: FaultView["evidence"] }) {
  if (!evidence) return null;
  return <p className="text-sm opacity-75">
    Rep {evidence.rep}: {evidence.label} {measurement(evidence.value, evidence.unit)}.
    {" "}Flagged {evidence.direction} {measurement(evidence.threshold, evidence.unit)}.
  </p>;
}

export function FeedbackDetails({ result }: { result: AnalysisResult }) {
  const columns = result.measurement_columns ?? [];
  return (
    <div className="space-y-5">
      {result.explanation && !result.top_fix?.observation && <section aria-label="Set feedback" className="card space-y-2 p-5">
        <h2 className="section-title">Set feedback</h2>
        <p className="text-sm leading-relaxed text-zinc-700">{result.explanation}</p>
      </section>}
      {result.other_faults.length > 0 && <section aria-label="Other feedback" className="space-y-3">
        <h2 className="section-title">Other feedback</h2>
        <p className="muted">Review these findings after addressing your top fix.</p>
        <ul className="space-y-3">
          {result.other_faults.map((fault) => <li key={fault.fault_id} className="card space-y-1.5 p-4 text-zinc-700">
            <p className="font-semibold tracking-tight text-ink">{fault.title}</p>
            {fault.safety && <span className="badge bg-red-500 text-white">Safety issue</span>}
            <p className="text-xs text-zinc-500 tabular-nums">Reps {fault.reps.join(", ")}</p>
            {fault.observation && <p className="text-sm">{fault.observation}</p>}
            <FaultEvidence evidence={fault.evidence} />
            {fault.corrections?.map((item) => <p key={item} className="text-sm">{item}</p>)}
          </li>)}
        </ul>
      </section>}
      {columns.length > 0 && result.measurements.length > 0 && <section aria-label="Measured movement" className="space-y-3">
        <h2 className="section-title">Rep measurements</h2>
        <div className="card overflow-x-auto">
          <table aria-label="Rep measurements" className="data-table">
            <thead className="border-b border-black/[0.06] bg-zinc-50/80"><tr>
              <th scope="col" className="px-4 py-2.5">Rep</th>
              {columns.map((column) => <th scope="col" key={column.metric} className="min-w-28 px-3 py-2.5">
                {column.label}{column.unit && ` (${column.unit})`}
              </th>)}
            </tr></thead>
            <tbody className="divide-y divide-black/[0.05]">{result.measurements.map((rep) => <tr key={rep.rep}>
              <th scope="row" className="px-4 py-2.5 tabular-nums">{rep.rep}</th>
              {columns.map((column) => <td key={column.metric} className="px-3 py-2.5 tabular-nums">
                {measurement(rep.metrics[column.metric], column.unit)}
              </td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </section>}
    </div>
  );
}
