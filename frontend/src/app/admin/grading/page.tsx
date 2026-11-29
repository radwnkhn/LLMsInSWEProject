"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AdminForbidden } from "@/components/AdminForbidden";
import { AdminGrading } from "@/components/AdminGrading";
import { getToken } from "@/lib/session";

export default function AdminGradingPage() {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [forbidden, setForbidden] = useState(false);
  const onForbidden = useCallback(() => setForbidden(true), []);
  useEffect(() => setToken(getToken()), []);
  if (forbidden) return <AdminForbidden />;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="page-title">Trainer grading</h1>
        <Link href="/admin" className="btn btn-secondary btn-sm">Analyses</Link>
      </div>
      {token !== undefined && <AdminGrading token={token} onForbidden={onForbidden} />}
    </div>
  );
}
