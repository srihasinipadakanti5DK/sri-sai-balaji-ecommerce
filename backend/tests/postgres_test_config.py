"""Safety harness configuration for disposable-only PostgreSQL testing.

Never reads backend/.env implicitly as a production connection source, refuses any
production database identifier, distinguishes local vs cloud disposable vs production,
and masks credentials in all messages.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import db_adapter

_DISPOSABLE_NAME_TOKENS = ("test", "disposable", "scratch", "qa", "sandbox", "ci_pg", "ephemeral")
_FORBIDDEN_PROD_TOKENS = ("prod", "production", "live", "primary", "main_db", "shopease_real", "billing_live")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_SAFE_DB_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]+$")


@dataclass(frozen=True)
class DisposablePGTarget:
    raw_url: str
    masked_url: str
    host: str
    port: Optional[int]
    database_name: str
    target_kind: str  # "local_disposable" or "cloud_disposable"


def mask_postgres_url(raw_url: Optional[str]) -> str:
    return db_adapter.redact_db_url(raw_url)


def classify_target_environment(
    raw_url: Optional[str],
    *,
    cloud_disposable_approved: bool = False,
) -> str:
    """Classify a PostgreSQL URL as 'local_disposable', 'cloud_disposable', or 'production'."""
    val = (raw_url or "").strip()
    if not val:
        return "production"
    parsed = urlparse(val)
    host = (parsed.hostname or "").strip().lower()
    db_name = (parsed.path or "").lstrip("/").strip().lower()

    if not db_name or any(tok in db_name for tok in _FORBIDDEN_PROD_TOKENS) or any(tok in host for tok in ("prod.", "production.")):
        return "production"
    if host in _LOCAL_HOSTS and any(tok in db_name for tok in _DISPOSABLE_NAME_TOKENS):
        return "local_disposable"
    if host not in _LOCAL_HOSTS and cloud_disposable_approved and any(tok in db_name for tok in _DISPOSABLE_NAME_TOKENS):
        return "cloud_disposable"
    return "production"


def validate_disposable_postgres_url(
    raw_url: Optional[str],
    *,
    cloud_disposable_approved: Optional[bool] = None,
    razorpay_mode: Optional[str] = None,
) -> DisposablePGTarget:
    """Validate and enforce disposable-only PostgreSQL target guarantees."""
    mode = (razorpay_mode if razorpay_mode is not None else os.getenv("RAZORPAY_MODE", "test")).strip().lower()
    if mode == "live":
        raise RuntimeError("Refusing PostgreSQL test execution when RAZORPAY_MODE=live.")

    val = (raw_url or "").strip()
    if not val:
        raise RuntimeError(
            "SHOPEASE_PG_DISPOSABLE_TEST_URL is unset. Refusing to inspect backend/.env or guess a database URL."
        )

    parsed = urlparse(val)
    if parsed.scheme.lower() not in ("postgresql", "postgres") or not parsed.hostname:
        raise RuntimeError(f"Invalid disposable PostgreSQL URL ({mask_postgres_url(val)}).")

    db_name = (parsed.path or "").lstrip("/").strip()
    if not db_name or not _SAFE_DB_NAME_RE.match(db_name):
        raise RuntimeError(f"Invalid disposable database name in URL ({mask_postgres_url(val)}).")

    cloud_ok = (
        cloud_disposable_approved
        if cloud_disposable_approved is not None
        else os.getenv("SHOPEASE_PG_CLOUD_DISPOSABLE_APPROVED", "").strip().lower() == "true"
    )
    kind = classify_target_environment(val, cloud_disposable_approved=cloud_ok)
    if kind == "production":
        raise RuntimeError(
            f"Refusing non-disposable or production PostgreSQL target ({mask_postgres_url(val)}). "
            "Requires a local disposable DB name (*test*, *disposable*, *sandbox*) or explicit cloud disposable approval."
        )

    return DisposablePGTarget(
        raw_url=val,
        masked_url=mask_postgres_url(val),
        host=(parsed.hostname or "").lower(),
        port=parsed.port,
        database_name=db_name,
        target_kind=kind,
    )


def verify_disposable_postgres_identity(conn, expected: DisposablePGTarget) -> dict:
    """Query PostgreSQL server identity at runtime and confirm DB name matches disposable expectations."""
    row = conn.execute("SELECT current_database() AS db_name").fetchone()
    actual_db = (row["db_name"] if row is not None else "").strip()
    if not actual_db or actual_db.lower() != expected.database_name.lower():
        raise RuntimeError(
            f"Connected PostgreSQL database '{actual_db}' does not match disposable target '{expected.database_name}'."
        )
    if any(tok in actual_db.lower() for tok in _FORBIDDEN_PROD_TOKENS):
        raise RuntimeError(f"Safety abort: connected PostgreSQL database '{actual_db}' resembles a production database.")
    if not any(tok in actual_db.lower() for tok in _DISPOSABLE_NAME_TOKENS):
        raise RuntimeError(f"Safety abort: database '{actual_db}' lacks an approved disposable marker.")
    return {"current_database": actual_db, "target_kind": expected.target_kind, "masked_url": expected.masked_url}


def get_disposable_pg_target_from_env() -> DisposablePGTarget:
    """Read ONLY explicit disposable PG test env var (never DATABASE_URL from .env)."""
    return validate_disposable_postgres_url(os.getenv("SHOPEASE_PG_DISPOSABLE_TEST_URL", ""))


def is_live_postgres_authorized() -> bool:
    """Return True ONLY when psycopg is installed, live tests are approved, and a safe disposable URL is set."""
    if not db_adapter.PSYCOPG_AVAILABLE:
        return False
    if os.getenv("SHOPEASE_PG_LIVE_TESTS_APPROVED", "").strip().lower() != "true":
        return False
    try:
        get_disposable_pg_target_from_env()
        return True
    except RuntimeError:
        return False
