"""Explicit, disposable-safe PostgreSQL schema initialization and validation module.

Never imported or executed implicitly by SQLite startup, and never runs SQLite
PRAGMA statements or SQLite-only DDL.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable, List, Tuple

REQUIRED_SCHEMA_VERSION = "8.5.001"
DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
DEFAULT_SEED_PATH = Path(__file__).resolve().parent / "seed_reference_data.sql"

_FORBIDDEN_SQLITE_TOKENS = (
    re.compile(r"\bPRAGMA\b", re.IGNORECASE),
    re.compile(r"\bAUTOINCREMENT\b", re.IGNORECASE),
    re.compile(r"COLLATE\s+NOCASE", re.IGNORECASE),
    re.compile(r"INSERT\s+OR\s+(?:IGNORE|REPLACE)", re.IGNORECASE),
    re.compile(r"\bsqlite_master\b", re.IGNORECASE),
    re.compile(r"\bDATETIME\s*\(", re.IGNORECASE),
)

_DESTRUCTIVE_DDL_TOKENS = (
    re.compile(r"\bDROP\s+(?:TABLE|SCHEMA|DATABASE|INDEX)\b", re.IGNORECASE),
    re.compile(r"\bTRUNCATE\b", re.IGNORECASE),
)


def split_sql_statements(sql_text: str) -> List[str]:
    """Split an SQL script cleanly into top-level statements while respecting quotes and comments."""
    statements: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        if ch == "'":
            start = i
            i += 1
            while i < n:
                if sql_text[i] == "'":
                    if i + 1 < n and sql_text[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            buf.append(sql_text[start:i])
            continue
        if ch == "-" and i + 1 < n and sql_text[i + 1] == "-":
            end = sql_text.find("\n", i + 2)
            if end == -1:
                break
            i = end + 1
            continue
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def validate_sql_script(sql_text: str, *, label: str = "script", allow_empty: bool = False) -> Tuple[List[str], List[str]]:
    """Perform static safety and structural checks on PostgreSQL SQL files without connecting to a DB."""
    errors: List[str] = []

    # Verify balanced single quotes and parentheses outside comments/strings
    in_sq = False
    paren_depth = 0
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        if in_sq:
            if ch == "'":
                if i + 1 < n and sql_text[i + 1] == "'":
                    i += 2
                    continue
                in_sq = False
            i += 1
            continue
        if ch == "-" and i + 1 < n and sql_text[i + 1] == "-":
            end = sql_text.find("\n", i + 2)
            i = n if end == -1 else end + 1
            continue
        if ch == "'":
            in_sq = True
        elif ch == "(":
            paren_depth += 1
        elif ch == ")":
            paren_depth -= 1
            if paren_depth < 0:
                errors.append(f"{label}: unmatched closing parenthesis at offset {i}")
                break
        i += 1
    if in_sq:
        errors.append(f"{label}: unterminated single-quoted string literal")
    if paren_depth != 0:
        errors.append(f"{label}: unbalanced parentheses (depth={paren_depth})")

    statements = split_sql_statements(sql_text)
    if not allow_empty and not statements:
        errors.append(f"{label}: contains no executable SQL statements")

    executable_sql = "\n".join(statements)
    for rx in _FORBIDDEN_SQLITE_TOKENS:
        if rx.search(executable_sql):
            errors.append(f"{label}: contains SQLite-only token matching {rx.pattern}")
    for rx in _DESTRUCTIVE_DDL_TOKENS:
        if rx.search(executable_sql):
            errors.append(f"{label}: contains forbidden destructive DDL matching {rx.pattern}")
    return statements, errors


def check_schema_version(conn, expected_version: str = REQUIRED_SCHEMA_VERSION) -> bool:
    """Verify PostgreSQL schema_migrations matches expected schema version explicitly."""
    row = conn.execute(
        "SELECT version FROM schema_migrations WHERE version = %s",
        (expected_version,),
    ).fetchone()
    if row is None:
        raise RuntimeError(
            f"PostgreSQL schema version '{expected_version}' is not applied in schema_migrations."
        )
    return True


def initialize_disposable_postgres_schema(
    *,
    disposable_url: str,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    seed_path: Path = DEFAULT_SEED_PATH,
    apply_seed: bool = True,
    confirm_disposable: bool = False,
) -> dict:
    """Apply PostgreSQL DDL and optional reference seeds to a verified disposable PG database only.

    Refuses to run unless confirm_disposable=True and disposable validation succeeds.
    """
    if not confirm_disposable:
        raise RuntimeError("Refusing to initialize PostgreSQL schema without explicit confirm_disposable=True.")

    # Import harness validator lazily so runtime production code has no test dependency.
    import sys
    tests_dir = Path(__file__).resolve().parents[1] / "tests"
    if str(tests_dir) not in sys.path:
        sys.path.insert(0, str(tests_dir))
    import postgres_test_config as pg_cfg  # noqa: E402
    import db_adapter  # noqa: E402

    target = pg_cfg.validate_disposable_postgres_url(disposable_url)
    if not db_adapter.PSYCOPG_AVAILABLE:
        raise RuntimeError("Cannot initialize PostgreSQL schema: 'psycopg' is not installed.")

    schema_sql = schema_path.read_text(encoding="utf-8")
    schema_stmts, schema_errs = validate_sql_script(schema_sql, label=schema_path.name)
    if schema_errs:
        raise RuntimeError(f"Invalid PostgreSQL schema script: {'; '.join(schema_errs)}")

    seed_stmts: List[str] = []
    if apply_seed:
        seed_sql = seed_path.read_text(encoding="utf-8")
        seed_stmts, seed_errs = validate_sql_script(seed_sql, label=seed_path.name)
        if seed_errs:
            raise RuntimeError(f"Invalid PostgreSQL seed script: {'; '.join(seed_errs)}")

    conn = db_adapter.open_connection(
        env_engine="postgresql",
        database_url=target.raw_url,
        shopease_env="test",
    )
    try:
        pg_cfg.verify_disposable_postgres_identity(conn, target)
        with conn:
            for stmt in schema_stmts:
                conn.execute(stmt)
            for stmt in seed_stmts:
                conn.execute(stmt)
            check_schema_version(conn, REQUIRED_SCHEMA_VERSION)
        return {
            "status": "initialized",
            "database_name": target.database_name,
            "target_kind": target.target_kind,
            "masked_url": target.masked_url,
            "schema_statements": len(schema_stmts),
            "seed_statements": len(seed_stmts),
            "schema_version": REQUIRED_SCHEMA_VERSION,
        }
    finally:
        conn.close()
