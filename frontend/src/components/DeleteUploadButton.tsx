"use client";

import { useState } from "react";

import { DeleteConfirmation } from "@/components/DeleteConfirmation";

export function DeleteUploadButton({ uploadId, onDelete }: { uploadId: string; onDelete: (id: string) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="rounded-lg px-2 py-1 text-sm font-medium text-red-600 transition hover:bg-red-50 hover:text-red-700">
        Delete upload
      </button>
      {open && <DeleteConfirmation kind="upload" onConfirm={() => onDelete(uploadId)} onClose={() => setOpen(false)} />}
    </>
  );
}
