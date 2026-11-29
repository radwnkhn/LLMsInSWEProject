import type { AnalysisResult, FaultView } from "@/lib/types";

const numbers = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
function measurement(value: number | null | undefined, unit: string) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not measured";
  return `${numbers.format(value)}${unit === "°" ? "°" : unit ? ` ${unit}` : ""}`;
}

export function FaultEvidence({ evidence }: { evidence: FaultView["evidence"] }) {
  if (!evidence) return null;
  return <p className="text-sm text-zinc-600">
    Rep {evidence.rep}: {evidence.label} {measurement(evidence.value, evidence.unit)}.
    {" "}Flagged {evidence.direction} {measurement(evidence.threshold, evidence.unit)}.
  </p>;
}

export function FeedbackDetails({ result }: { result: AnalysisResult }) {
  const columns = result.measurement_columns ?? [];
  return (
    <div className="space-y-5">
      {result.explanation && !result.top_fix?.observation && <section aria-label="Set feedback" className="space-y-2 rounded-xl bg-zinc-100 p-4">
        <h2 className="text-lg font-semibold">Set feedback</h2>
        <p className="text-sm leading-relaxed text-zinc-700">{result.explanation}</p>
      </section>}
      {result.other_faults.length > 0 && <section aria-label="Other feedback" className="space-y-2">
        <h2 className="text-lg font-semibold">Other feedback</h2>
        <p className="text-sm text-zinc-600">Review these findings after addressing your top fix.</p>
        <ul className="space-y-3">
          {result.other_faults.map((fault) => <li key={fault.fault_id} className="space-y-1 rounded-xl border border-zinc-200 p-3">
            <p className="font-medium">{fault.title}</p>
            {fault.safety && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Safety issue</span>}
            <p className="text-sm text-zinc-600">Reps {fault.reps.join(", ")}</p>
            {fault.observation && <p className="text-sm">{fault.observation}</p>}
            <FaultEvidence evidence={fault.evidence} />
            {fault.corrections?.map((item) => <p key={item} className="text-sm">{item}</p>)}
          </li>)}
        </ul>
      </section>}
      {columns.length > 0 && result.measurements.length > 0 && <section aria-label="Measured movement" className="space-y-2">
        <h2 className="text-lg font-semibold">Rep measurements</h2>
        <div className="overflow-x-auto rounded-xl border border-zinc-200">
          <table aria-label="Rep measurements" className="w-full text-left text-sm">
            <thead className="bg-zinc-100"><tr>
              <th scope="col" className="px-3 py-2">Rep</th>
              {columns.map((column) => <th scope="col" key={column.metric} className="min-w-28 px-3 py-2">
                {column.label}{column.unit && ` (${column.unit})`}
              </th>)}
            </tr></thead>
            <tbody className="divide-y divide-zinc-200">{result.measurements.map((rep) => <tr key={rep.rep}>
              <th scope="row" className="px-3 py-2">{rep.rep}</th>
              {columns.map((column) => <td key={column.metric} className="px-3 py-2">
                {measurement(rep.metrics[column.metric], column.unit)}
              </td>)}
            </tr>)}</tbody>
          </table>
        </div>
      </section>}
    </div>
  );
}
