import { useId } from "react";

import type { NotMeasuredCheck } from "@/lib/types";

export function NotMeasured({ items }: { items: NotMeasuredCheck[] }) {
  const titleId = useId();
  if (!items.length) return null;
  return (
    <section aria-labelledby={titleId} className="space-y-2">
      <h2 id={titleId} aria-label="Not measured" className="section-title">Analysis limitations</h2>
      <p className="muted">These checks couldn&apos;t be measured from this video.</p>
      <ul className="card divide-y divide-black/[0.05] overflow-hidden text-sm">
        {items.map((i) => <li key={i.check} className="px-4 py-2.5 text-zinc-700">{`${i.name}: ${i.reason}`}</li>)}
      </ul>
    </section>
  );
}
