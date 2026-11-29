"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { clearSession, getToken } from "@/lib/session";

const LINKS = [
  { href: "/upload", label: "Upload" },
  { href: "/history", label: "History" },
  { href: "/settings", label: "Settings" },
];

type Roles = { admin: boolean; trainer: boolean };
const NO_ROLES: Roles = { admin: false, trainer: false };

export function NavBar() {
  const pathname = usePathname();
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [roles, setRoles] = useState<Roles>(NO_ROLES);
  useEffect(() => setToken(getToken()), [pathname]);

  // Look the role up once per session, not on every page change. Any failure just hides the role links;
  // the admin and trainer pages still check access themselves.
  useEffect(() => {
    setRoles(NO_ROLES);
    if (!token) return;
    let stopped = false;
    api.me(token)
      .then((user) => { if (!stopped) setRoles({ admin: user.is_admin, trainer: Boolean(user.is_trainer) }); })
      .catch(() => {});
    return () => { stopped = true; };
  }, [token]);

  async function logout() {
    const current = getToken();
    clearSession();
    setToken(null);
    if (current) await api.logout(current).catch(() => {});
    router.push("/login");
  }

  const links = [
    ...LINKS,
    ...(roles.trainer ? [{ href: "/grading", label: "Grading" }] : []),
    ...(roles.admin ? [{ href: "/admin", label: "Admin" }] : []),
  ];

  return (
    <nav className="sticky top-0 z-40 border-b border-black/[0.06] bg-canvas/75 backdrop-blur-xl backdrop-saturate-150">
      <div className="mx-auto flex w-full max-w-xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-5">
        {/* Don't cache an unauthenticated redirect before the user signs in. */}
        <Link href="/upload" prefetch={false} className="group flex items-center gap-2 text-lg font-semibold tracking-tight text-ink">
          <span aria-hidden="true"
            className="grid size-8 place-items-center rounded-xl bg-ink text-volt-400 shadow-md transition group-hover:rotate-[-6deg]">
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
              <path d="M4 9v6M8 6v12M16 6v12M20 9v6M8 12h8" />
            </svg>
          </span>
          Alibi
        </Link>
        {token && (
          <button type="button" onClick={() => void logout()}
            className="shrink-0 rounded-full px-3 py-1.5 text-sm font-medium text-zinc-500 transition hover:bg-black/[0.05] hover:text-ink">
            Log out
          </button>
        )}
        {token && (
          <div className="-mx-1 flex w-full items-center gap-0.5 overflow-x-auto px-1 text-sm whitespace-nowrap [scrollbar-width:none] sm:gap-1 [&::-webkit-scrollbar]:hidden">
            {links.map(({ href, label }) => {
              const active = pathname === href || pathname?.startsWith(`${href}/`);
              const role = href === "/admin" || href === "/grading";
              return (
                <Link key={href} href={href} aria-current={active ? "page" : undefined}
                  className={`shrink-0 rounded-full px-2.5 py-1.5 font-medium transition sm:px-3 ${active
                    ? role ? "bg-volt-400 text-ink shadow-sm" : "bg-ink text-white shadow-sm"
                    : role ? "text-volt-700 ring-1 ring-volt-400/70 ring-inset hover:bg-volt-200/60"
                      : "text-zinc-600 hover:bg-black/[0.05] hover:text-ink"}`}>
                  {label}
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </nav>
  );
}
