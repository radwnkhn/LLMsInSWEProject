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

export function FeedbackDetails({ result, activeRep, onWatchRep }: {
  result: AnalysisResult;
  activeRep?: number | null;
  onWatchRep?: (rep: number) => void;
}) {
  const columns = result.measurement_columns ?? [];
  return (
    <div className="space-y-7 empty:hidden">
      {result.explanation && !result.top_fix?.observation && <section aria-label="Set feedback" className="space-y-2 rounded-xl bg-sage p-5">
        <h2 className="section-title">Set feedback</h2>
        <p className="text-sm leading-relaxed text-zinc-700">{result.explanation}</p>
      </section>}
      {result.other_faults.length > 0 && <section aria-label="Other feedback" className="space-y-3">
        <h2 className="section-title">Other feedback</h2>
        <ul className="border-t border-forest/15">
          {result.other_faults.map((fault) => {
            const rep = fault.evidence?.rep ?? fault.reps[0];
            const canWatch = onWatchRep && result.rep_breakdown?.rows.some((row) => row.rep === rep);
            return (
              <li key={fault.fault_id}>
                <details className="coach-insight" data-active={activeRep != null && fault.reps.includes(activeRep)}>
                  <summary>
                    <span>{fault.title}</span>
                    <span className="text-xs font-medium text-zinc-600">Reps {fault.reps.join(", ")}</span>
                    {fault.safety && <span className="badge status-safety">Safety issue</span>}
                  </summary>
                  <div className="space-y-2 px-4 pb-4 text-sm">
                    {fault.observation && <p>{fault.observation}</p>}
                    <FaultEvidence evidence={fault.evidence} />
                    {fault.corrections?.map((item) => <p key={item}>{item}</p>)}
                    {canWatch && <button type="button" className="btn btn-secondary btn-sm" onClick={() => onWatchRep(rep)}>
                      Watch rep {rep}
                    </button>}
                  </div>
                </details>
              </li>
            );
          })}
        </ul>
      </section>}
      {columns.length > 0 && result.measurements.length > 0 && <section aria-label="Measured movement" className="space-y-3">
        <h2 className="section-title">Rep measurements</h2>
        <div className="measurement-scroll" tabIndex={0} role="region" aria-label="Scrollable rep measurements">
          <table aria-label="Rep measurements" className="data-table">
            <thead className="border-b border-black/[0.06] bg-zinc-50/80"><tr>
              <th scope="col" className="px-4 py-2.5">Rep</th>
              {columns.map((column) => <th scope="col" key={column.metric} className="min-w-28 px-3 py-2.5">
                {column.label}{column.unit && ` (${column.unit})`}
              </th>)}
            </tr></thead>
            <tbody className="divide-y divide-black/[0.08]">{result.measurements.map((rep) => <tr key={rep.rep} data-active={activeRep === rep.rep}>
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
