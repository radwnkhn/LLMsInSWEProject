"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

/** Deployment check: can this frontend reach the backend? */
export default function StatusPage() {
  const [state, setState] = useState("checking…");
  useEffect(() => {
    api.health().then((r) => setState(r.status)).catch(() => setState("unreachable"));
  }, []);
  return (
    <div className="space-y-4">
      <h1 className="page-title">Status</h1>
      <p role="status" className="card p-5 text-sm font-medium">Backend: {state}</p>
    </div>
  );
}
