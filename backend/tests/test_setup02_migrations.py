"""SETUP-02: track which migrations a database has, so a missing one can't go unnoticed.

The pure tests always run. The Postgres tests run when TEST_DATABASE_URL points at a disposable
database (CI starts one); they wipe its public, auth and storage schemas.
"""
import os
from pathlib import Path

import pytest

from app import migrations

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT / "supabase" / "migrations"
STUB = Path(__file__).parent / "fixtures" / "supabase_stub.sql"


# ---- [unit] ----

def test_setup02_migration_files_are_listed_in_filename_order(tmp_path):
    for name in ("20260102_b.sql", "20260101_a.sql", "notes.txt", "20260103_c.sql"):
        (tmp_path / name).write_text("select 1;")
    assert [p.name for p in migrations.migration_files(tmp_path)] == ["20260101_a.sql", "20260102_b.sql", "20260103_c.sql"]


def test_setup02_pending_keeps_order_and_skips_applied(tmp_path):
    files = [tmp_path / n for n in ("1_a.sql", "2_b.sql", "3_c.sql")]
    assert [p.name for p in migrations.pending(files, {"2_b.sql"})] == ["1_a.sql", "3_c.sql"]
    assert migrations.pending(files, {"1_a.sql", "2_b.sql", "3_c.sql"}) == []


def test_setup02_repo_migrations_are_all_found():
    names = [p.name for p in migrations.migration_files(MIGRATIONS_DIR)]
    assert names and names == sorted(names)
    assert "20261114000000_us28_more_lifts.sql" in names


def test_setup02_status_report_names_pending_files(tmp_path):
    files = [tmp_path / n for n in ("1_a.sql", "2_b.sql")]
    report = migrations.status_report(files, {"1_a.sql"}, tracked=True)
    assert "applied  1_a.sql" in report and "PENDING  2_b.sql" in report
    assert "1 pending" in report


def test_setup02_status_report_explains_an_untracked_database(tmp_path):
    report = migrations.status_report([tmp_path / "1_a.sql"], set(), tracked=False)
    assert "not tracked" in report and "baseline" in report


# ---- [integration] live Postgres ----

PG_URL = os.environ.get("TEST_DATABASE_URL")
needs_pg = pytest.mark.skipif(not PG_URL, reason="set TEST_DATABASE_URL to run the Postgres tests")


@pytest.fixture
def pg():
    import psycopg

    conn = psycopg.connect(PG_URL, autocommit=True)
    conn.execute("drop schema if exists public cascade; drop schema if exists auth cascade; "
                 "drop schema if exists storage cascade; create schema public;")
    conn.execute(STUB.read_text())
    conn.autocommit = False
    yield conn
    conn.rollback()
    conn.close()


def _write(tmp_path, name, sql):
    (tmp_path / name).write_text(sql)
    return migrations.migration_files(tmp_path)


@needs_pg
def test_setup02_status_on_an_untracked_database_changes_nothing(pg):
    assert migrations.applied(pg) is None
    assert pg.execute("select to_regclass('public.schema_migrations')").fetchone()[0] is None


@needs_pg
def test_setup02_apply_runs_every_repo_migration_once_and_records_it(pg):
    files = migrations.migration_files(MIGRATIONS_DIR)
    assert [p.name for p in migrations.apply_pending(pg, files)] == [p.name for p in files]
    assert migrations.applied(pg) == {p.name for p in files}
    # The us28 constraint is what was missing in practice: a Romanian deadlift upload must now be allowed.
    check = pg.execute("select pg_get_constraintdef(oid) from pg_constraint where conname = 'uploads_lift_check'").fetchone()[0]
    assert "romanian_deadlift" in check
    assert migrations.apply_pending(pg, files) == []


@needs_pg
def test_setup02_apply_runs_only_new_files(pg, tmp_path):
    files = _write(tmp_path, "1_a.sql", "create table public.a (id int);")
    migrations.apply_pending(pg, files)
    files = _write(tmp_path, "2_b.sql", "create table public.b (id int);")
    assert [p.name for p in migrations.apply_pending(pg, files)] == ["2_b.sql"]
    assert migrations.applied(pg) == {"1_a.sql", "2_b.sql"}


@needs_pg
def test_setup02_failed_migration_is_rolled_back_and_not_recorded(pg, tmp_path):
    import psycopg

    _write(tmp_path, "1_ok.sql", "create table public.ok (id int);")
    files = _write(tmp_path, "2_bad.sql", "create table public.half (id int); select * from public.missing_table;")
    with pytest.raises(psycopg.Error):
        migrations.apply_pending(pg, files)
    assert migrations.applied(pg) == {"1_ok.sql"}
    assert pg.execute("select to_regclass('public.half')").fetchone()[0] is None


@needs_pg
def test_setup02_baseline_records_files_without_running_them(pg, tmp_path):
    files = _write(tmp_path, "1_a.sql", "create table public.never_created (id int);")
    assert [p.name for p in migrations.baseline(pg, files)] == ["1_a.sql"]
    assert migrations.applied(pg) == {"1_a.sql"}
    assert pg.execute("select to_regclass('public.never_created')").fetchone()[0] is None


@needs_pg
def test_setup02_tracking_table_is_not_readable_by_signed_in_users(pg, tmp_path):
    import psycopg

    migrations.baseline(pg, _write(tmp_path, "1_a.sql", "select 1;"))
    pg.commit()
    pg.execute("set role authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        pg.execute("select * from public.schema_migrations").fetchall()


# ---- [unit] [integration] command line ----

def test_setup02_cli_needs_a_database_url(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert migrations.main(["migrations", "status"]) == 2
    assert "DATABASE_URL" in capsys.readouterr().out


def test_setup02_cli_rejects_an_unknown_command(capsys):
    assert migrations.main(["migrations", "drop-everything"]) == 2
    assert "status" in capsys.readouterr().out


@needs_pg
def test_setup02_cli_status_fails_until_migrations_are_applied(pg, monkeypatch, tmp_path, capsys):
    pg.commit()
    (tmp_path / "1_a.sql").write_text("create table public.cli_a (id int);")
    monkeypatch.setenv("DATABASE_URL", PG_URL)
    monkeypatch.setattr(migrations, "MIGRATIONS_DIR", tmp_path)
    monkeypatch.setattr(migrations, "migration_files", lambda directory=tmp_path: sorted(tmp_path.glob("*.sql")))
    assert migrations.main(["migrations", "status"]) == 1
    assert "not tracked" in capsys.readouterr().out
    assert migrations.main(["migrations", "apply"]) == 0
    out = capsys.readouterr().out
    assert "applied  1_a.sql" in out and "0 pending" in out
    (tmp_path / "2_b.sql").write_text("create table public.cli_b (id int);")
    assert migrations.main(["migrations", "status"]) == 1
    assert "PENDING  2_b.sql" in capsys.readouterr().out
    assert migrations.main(["migrations", "baseline"]) == 0
    assert "recorded 2_b.sql" in capsys.readouterr().out
