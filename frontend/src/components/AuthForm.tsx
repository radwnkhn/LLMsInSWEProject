"use client";

import { useId, useState, type FormEvent } from "react";

import { ApiError } from "@/lib/api";
import type { Session } from "@/lib/types";

type Props = {
  mode: "login" | "signup";
  submit: (email: string, password: string) => Promise<Session>;
  onSuccess: (session: Session) => void;
};

export function AuthForm({ mode, submit, onSuccess }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";
  const hintId = useId();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      onSuccess(await submit(email, password));
    } catch (err) {
      setError(err instanceof ApiError && err.status >= 400 ? err.detail : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <label className="block">
        <span className="field-label">Email</span>
        <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)}
          className="field mt-1.5 w-full" />
      </label>
      <div>
        <label className="block">
          <span className="field-label">Password</span>
          <input type="password" required minLength={signup ? 8 : undefined} aria-describedby={signup ? hintId : undefined}
            autoComplete={signup ? "new-password" : "current-password"} value={password}
            onChange={(e) => setPassword(e.target.value)} className="field mt-1.5 w-full" />
        </label>
        {signup && <p id={hintId} className="mt-1 text-xs text-zinc-500">At least 8 characters</p>}
      </div>
      {error && <p role="alert" className="alert-error">{error}</p>}
      <button type="submit" disabled={busy}
        className="btn btn-primary btn-lg w-full">
        {signup ? "Create account" : "Log in"}
      </button>
    </form>
  );
}
