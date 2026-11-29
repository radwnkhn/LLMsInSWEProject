"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { ApiError } from "@/lib/api";

type Props = {
  kind: "upload" | "account";
  onConfirm: () => Promise<void>;
  onClose: () => void;
  // US-27 moderation reuses this dialog with its own wording and a reason picker.
  title?: string;
  description?: string;
  confirmLabel?: string;
  pendingLabel?: string;
  confirmDisabled?: boolean;
  children?: ReactNode;
};

export function DeleteConfirmation({ kind, onConfirm, onClose, title, description, confirmLabel, pendingLabel,
  confirmDisabled = false, children }: Props) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    cancel.current?.focus();
    return () => { if (previous?.isConnected) previous.focus(); };
  }, []);

  async function confirm() {
    if (pending || confirmDisabled) return;
    setPending(true);
    setError(null);
    try {
      await onConfirm();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Couldn't complete deletion. Check your connection and try again.");
      setPending(false);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      if (!pending) onClose();
    }
    if (event.key === "Tab") {
      const buttons = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
      const first = buttons[0], last = buttons[buttons.length - 1];
      if (!first) event.preventDefault();
      else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-sm">
      <div role="dialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={descriptionId}
        onKeyDown={onKeyDown} className="w-full max-w-md space-y-4 rounded-3xl bg-white p-6 shadow-2xl ring-1 ring-black/5">
        <h2 id={titleId} className="text-xl font-semibold tracking-tight">
          {title ?? (kind === "account" ? "Delete your account?" : "Delete this upload?")}
        </h2>
        <p id={descriptionId} className="text-sm leading-relaxed text-zinc-600">
          {description ?? (kind === "account"
            ? "This permanently removes your account and all your uploads, videos, frames, measurements and AI feedback. This cannot be undone."
            : "This permanently removes this video, frames, measurements and AI feedback, including any retried analyses. This cannot be undone.")}
        </p>
        {children}
        {error && <p role="alert" className="alert-error">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2.5 pt-1">
          <button ref={cancel} type="button" disabled={pending} onClick={onClose}
            className="btn btn-secondary">Cancel</button>
          <button type="button" disabled={pending || confirmDisabled} onClick={() => void confirm()}
            className="btn btn-danger">
            {pending ? (pendingLabel ?? "Deleting…") : (confirmLabel ?? (kind === "account" ? "Delete account" : "Delete upload"))}
          </button>
        </div>
      </div>
    </div>
  );
}
