"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { AuthForm } from "@/components/AuthForm";
import { api } from "@/lib/api";
import { setSession } from "@/lib/session";
import type { Session } from "@/lib/types";

export function AuthPage({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const target = next && next.startsWith("/") && !next.startsWith("//") ? next : "/upload";

  function done(session: Session) {
    setSession(session.access_token);
    router.push(target);
  }

  return (
    <div className="mx-auto max-w-sm space-y-6 pt-4 sm:pt-10">
      <div className="space-y-3 text-center">
        <span className="badge bg-ink text-volt-400">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-volt-400" />
          AI form coach
        </span>
        <h1 className="page-title">{mode === "signup" ? "Create your account" : "Log in"}</h1>
        <p className="muted">One fix and one cue per set, backed by measurements from your video.</p>
      </div>
      {mode === "login" && params.get("deleted") === "1" && <p role="status" className="alert-ok">Your account was deleted.</p>}
      <div className="card p-5 sm:p-6">
        <AuthForm mode={mode} submit={mode === "signup" ? api.signup : api.login} onSuccess={done} />
      </div>
      <p className="muted text-center">
        {mode === "signup"
          ? <>Already have an account? <Link href="/login" className="underline">Log in</Link></>
          : <>New here? <Link href="/signup" className="underline">Create an account</Link></>}
      </p>
    </div>
  );
}
