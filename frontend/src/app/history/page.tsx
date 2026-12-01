"use client";

import { useEffect, useState } from "react";

import { HistoryList } from "@/components/HistoryList";
import { api } from "@/lib/api";
import { getToken } from "@/lib/session";
import type { HistoryItem } from "@/lib/types";

export default function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    api.history(getToken()).then((r) => setItems(r.items)).catch(() => setError(true));
  }, []);
  return (
    <div className="training-page">
      <header className="training-masthead">
        <h1 className="display-title">Your uploads</h1>
        <p>Revisit your sets and compare measurements for the same lift.</p>
      </header>
      {error && <p role="alert" className="alert-error">Couldn&apos;t load your history.</p>}
      {!items && !error && <p role="status" className="muted">Loading your uploads…</p>}
      {items && <HistoryList items={items} onDelete={async (uploadId) => {
        await api.deleteUpload(uploadId, getToken());
        setItems((previous) => previous?.filter((item) => item.upload_id !== uploadId) ?? []);
      }} />}
    </div>
  );
}
