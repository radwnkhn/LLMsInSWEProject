"use client";

import { useState } from "react";

import { DeleteConfirmation } from "@/components/DeleteConfirmation";

export function DeleteAccountForm({ deleteAccount, onDeleted }: { deleteAccount: () => Promise<void>; onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="card space-y-3 border-red-200/70 p-5">
      <h2 className="section-title">Delete your account</h2>
      <p className="muted">Permanently delete your account and everything you uploaded. You will be signed out on every session.</p>
      <button type="button" onClick={() => setOpen(true)} className="btn btn-danger">
        Delete account
      </button>
      {open && <DeleteConfirmation kind="account" onClose={() => setOpen(false)} onConfirm={async () => {
        await deleteAccount();
        onDeleted();
      }} />}
    </section>
  );
}
