"""Apply legacy DDL to the local Oracle, SQL Server and Postgres containers.

    python legacy/seed/apply_ddl.py          # drop + recreate every legacy object
    python legacy/seed/apply_ddl.py --wait   # only wait until all three databases accept logins
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / "legacy"

load_dotenv(ROOT / ".env")


# ---------------------------------------------------------------- connections
def oracle_conn():
    import oracledb

    return oracledb.connect(
        user=os.environ.get("ORACLE_APP_USER") or os.environ.get("ORACLE_USER", "homeward"),
        password=os.environ.get("ORACLE_APP_PASSWORD") or os.environ.get("ORACLE_PASSWORD", "change_me_oracle"),
        dsn=os.environ.get(
            "ORACLE_DSN",
            f"{os.environ.get('ORACLE_HOST', 'localhost')}:{os.environ.get('ORACLE_PORT', '1521')}/"
            f"{os.environ.get('ORACLE_SERVICE', 'XEPDB1')}",
        ),
    )


def mssql_conn(database: str | None = None):
    import pymssql

    return pymssql.connect(
        server=os.environ.get("MSSQL_HOST", "localhost"),
        port=os.environ.get("MSSQL_PORT", "1433"),
        user="sa",
        password=os.environ.get("MSSQL_SA_PASSWORD") or os.environ.get("MSSQL_PASSWORD", "Change_me_sqlserver_1"),
        database=database or os.environ.get("MSSQL_DB", "homeward_loyalty"),
        autocommit=True,
    )


def pg_conn():
    import psycopg

    return psycopg.connect(
        host=os.environ.get("PG_HOST", "localhost"),
        port=os.environ.get("PG_PORT", "5432"),
        dbname=os.environ.get("PG_DB") or os.environ.get("POSTGRES_DB", "homeward"),
        user=os.environ.get("PG_USER") or os.environ.get("POSTGRES_USER", "homeward"),
        password=os.environ.get("PG_PASSWORD") or os.environ.get("POSTGRES_PASSWORD", "change_me_postgres"),
        autocommit=True,
    )


# ---------------------------------------------------------------- splitting
def split_oracle(sql: str) -> list[str]:
    """Statements end with a line that contains only '/'."""
    parts = re.split(r"^\s*/\s*$", sql, flags=re.MULTILINE)
    return [p.strip() for p in parts if _has_code(p)]


def split_tsql(sql: str) -> list[str]:
    """Batches are separated by a line that contains only 'GO'."""
    parts = re.split(r"^\s*GO\s*$", sql, flags=re.MULTILINE | re.IGNORECASE)
    return [p.strip() for p in parts if _has_code(p)]


def _has_code(chunk: str) -> bool:
    lines = [ln for ln in chunk.splitlines() if ln.strip() and not ln.strip().startswith("--")]
    return bool(lines)


# ---------------------------------------------------------------- appliers
def apply_oracle() -> None:
    files = sorted((LEGACY / "oracle" / "ddl").glob("*.sql")) + [
        LEGACY / "oracle" / "plsql" / "pkg_booking_rules.pks",
        LEGACY / "oracle" / "plsql" / "pkg_booking_rules.pkb",
        LEGACY / "oracle" / "plsql" / "trg_booking_audit.sql",
    ]
    with oracle_conn() as conn, conn.cursor() as cur:
        for f in files:
            for stmt in split_oracle(f.read_text()):
                cur.execute(stmt)
            print(f"  oracle    {f.name}")
        conn.commit()
        cur.execute(
            "SELECT object_name, object_type FROM user_objects WHERE status = 'INVALID'"
        )
        invalid = cur.fetchall()
        if invalid:
            raise RuntimeError(f"Invalid Oracle objects after DDL: {invalid}")


def apply_sqlserver() -> None:
    db = os.environ.get("MSSQL_DB", "homeward_loyalty")
    with mssql_conn("master") as conn:
        cur = conn.cursor()
        cur.execute(f"IF DB_ID('{db}') IS NULL CREATE DATABASE [{db}]")
    with mssql_conn(db) as conn:
        cur = conn.cursor()
        for f in sorted((LEGACY / "sqlserver" / "ddl").glob("*.sql")):
            for batch in split_tsql(f.read_text()):
                cur.execute(batch)
            print(f"  sqlserver {f.name}")


def apply_postgres() -> None:
    with pg_conn() as conn:
        for f in sorted((LEGACY / "postgres" / "ddl").glob("*.sql")):
            conn.execute(f.read_text())
            print(f"  postgres  {f.name}")


# ---------------------------------------------------------------- waiting
def wait_for(name: str, connect: Callable, timeout_s: int = 600) -> None:
    deadline = time.time() + timeout_s
    while True:
        try:
            connect().close()
            print(f"  {name} is ready")
            return
        except Exception as exc:  # noqa: BLE001 - any connection error means "not yet"
            if time.time() > deadline:
                raise TimeoutError(f"{name} not ready after {timeout_s}s: {exc}") from exc
            time.sleep(5)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait", action="store_true", help="only wait for the databases")
    args = parser.parse_args()

    if args.wait:
        wait_for("oracle", oracle_conn)
        wait_for("sqlserver", lambda: mssql_conn("master"))
        wait_for("postgres", pg_conn)
        return 0

    apply_oracle()
    apply_sqlserver()
    apply_postgres()
    return 0


if __name__ == "__main__":
    sys.exit(main())
