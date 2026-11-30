"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { clearSession, getToken } from "@/lib/session";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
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
    <nav aria-label="Main navigation" className="site-nav">
      <div className="site-nav-inner">
        {/* Don't cache an unauthenticated redirect before the user signs in. */}
        <Link href={token ? "/dashboard" : "/upload"} prefetch={false} aria-label="Alibi"
          className="group flex items-center gap-2.5 text-2xl leading-none font-extrabold tracking-[-0.065em] text-white">
          <Image src="/icon.svg" alt="" width={34} height={34} unoptimized
            className="transition-transform group-hover:-rotate-6" />
          <span>alibi<span aria-hidden="true" className="text-volt-400">.</span></span>
        </Link>
        {token && (
          <button type="button" onClick={() => void logout()}
            className="nav-logout">
            Log out
          </button>
        )}
        {token && (
          <div className="nav-links">
            {links.map(({ href, label }) => {
              const active = pathname === href || pathname?.startsWith(`${href}/`);
              const role = href === "/admin" || href === "/grading";
              return (
                <Link key={href} href={href} aria-current={active ? "page" : undefined}
                  className={`nav-link ${role ? "nav-role-link" : ""}`}>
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
