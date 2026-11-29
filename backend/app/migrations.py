"""SETUP-02: apply supabase/migrations in filename order and record which ones a database has.

    python -m app.migrations status     # list applied and pending files; exits 1 if any are pending
    python -m app.migrations apply      # run pending files in order, each in its own transaction
    python -m app.migrations baseline   # record every file as applied without running it

Uses DATABASE_URL (backend/.env). `baseline` is for a database whose migrations were applied by hand
before this tracking existed: check its schema first, because baseline trusts that they all ran.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"

# Service-only: row-level security on with no policies, so signed-in users can't read it.
_TABLE = """
create table if not exists public.schema_migrations (
  filename text primary key,
  applied_at timestamptz not null default now()
);
alter table public.schema_migrations enable row level security;
revoke all on public.schema_migrations from anon, authenticated;
"""


def migration_files(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return sorted(directory.glob("*.sql"), key=lambda p: p.name)


def pending(files: list[Path], done: set[str]) -> list[Path]:
    return [p for p in files if p.name not in done]


def applied(conn) -> set[str] | None:
    """Filenames recorded as applied, or None when the database isn't tracked yet. Never writes."""
    if conn.execute("select to_regclass('public.schema_migrations')").fetchone()[0] is None:
        return None
    return {row[0] for row in conn.execute("select filename from public.schema_migrations")}


def _ensure_table(conn) -> None:
    with conn.transaction():
        conn.execute(_TABLE)


def apply_pending(conn, files: list[Path]) -> list[Path]:
    """Run each pending file and record it in one transaction, so a failure leaves no half-applied file."""
    _ensure_table(conn)
    ran = []
    for path in pending(files, applied(conn) or set()):
        with conn.transaction():
            conn.execute(path.read_text())
            conn.execute("insert into public.schema_migrations (filename) values (%s)", (path.name,))
        ran.append(path)
    return ran


def baseline(conn, files: list[Path]) -> list[Path]:
    _ensure_table(conn)
    todo = pending(files, applied(conn) or set())
    with conn.transaction():
        for path in todo:
            conn.execute("insert into public.schema_migrations (filename) values (%s)", (path.name,))
    return todo


def status_report(files: list[Path], done: set[str], tracked: bool) -> str:
    if not tracked:
        return ("This database is not tracked yet (no public.schema_migrations table).\n"
                "If every migration was already applied by hand, run `baseline`; otherwise run `apply`.")
    lines = [f"{'applied ' if p.name in done else 'PENDING '} {p.name}" for p in files]
    waiting = len(pending(files, done))
    lines.append(f"{len(files) - waiting} applied, {waiting} pending")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    import psycopg

    command = argv[1] if len(argv) > 1 else "status"
    if command not in ("status", "apply", "baseline"):
        print(__doc__)
        return 2
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Set DATABASE_URL (see backend/.env.example).")
        return 2
    files = migration_files()
    # autocommit: each file's `conn.transaction()` is then a real transaction, committed on its own.
    with psycopg.connect(url, autocommit=True) as conn:
        if command == "apply":
            for path in apply_pending(conn, files):
                print(f"applied  {path.name}")
        elif command == "baseline":
            for path in baseline(conn, files):
                print(f"recorded {path.name}")
        done = applied(conn)
        print(status_report(files, done or set(), tracked=done is not None))
        return 0 if done is not None and not pending(files, done) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
