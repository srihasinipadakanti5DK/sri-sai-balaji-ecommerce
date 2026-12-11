"""Dual database adapter supporting SQLite (default) and optional PostgreSQL (Psycopg 3)."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence
from urllib.parse import urlparse
import logging
import os
import re
import sqlite3
import threading

logger = logging.getLogger("shopease.db_adapter")

try:
    import psycopg  # type: ignore
    import psycopg_pool  # type: ignore
    from psycopg import errors as pg_errors  # type: ignore
    from psycopg.rows import dict_row as pg_dict_row  # type: ignore

    PSYCOPG_AVAILABLE = True
except ImportError:  # pragma: no cover - optional until PostgreSQL dependencies are approved
    psycopg = None
    psycopg_pool = None
    pg_errors = None
    pg_dict_row = None
    PSYCOPG_AVAILABLE = False

_DOLLAR_TAG_RE = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$")
_VALID_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_POSTGRES_SCHEMES = ("postgresql", "postgres")


@dataclass(frozen=True)
class DBConfig:
    engine: str  # "sqlite" or "postgresql"
    sqlite_path: Optional[Path] = None
    postgres_url: Optional[str] = None
    pool_min: int = 2
    pool_max: int = 10
    pool_timeout: float = 10.0
    pool_max_idle: float = 300.0
    pool_max_lifetime: float = 1800.0


def redact_db_url(raw_url: Optional[str]) -> str:
    """Return a sanitized database target string with credentials masked."""
    val = (raw_url or "").strip()
    if not val:
        return "<unset>"
    try:
        parsed = urlparse(val)
        scheme = parsed.scheme or "db"
        host = parsed.hostname or "<unknown-host>"
        port = f":{parsed.port}" if parsed.port else ""
        path = parsed.path or ""
        if parsed.username or parsed.password:
            return f"{scheme}://***:***@{host}{port}{path}"
        return f"{scheme}://{host}{port}{path}"
    except Exception:
        return "<redacted-db-url>"


def _parse_int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, int(raw))
    except ValueError as exc:
        raise RuntimeError(f"Invalid integer configuration for {name}") from exc


def _parse_float_env(name: str, default: float, minimum: float = 0.5) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return max(minimum, float(raw))
    except ValueError as exc:
        raise RuntimeError(f"Invalid numeric configuration for {name}") from exc


def resolve_db_config(
    *,
    sqlite_path: Optional[Path] = None,
    env_engine: Optional[str] = None,
    database_url: Optional[str] = None,
    test_database_url: Optional[str] = None,
    shopease_env: Optional[str] = None,
) -> DBConfig:
    """Resolve active database engine explicitly without silently falling back from PostgreSQL to SQLite."""
    env_mode = (shopease_env if shopease_env is not None else os.getenv("SHOPEASE_ENV", "development")).strip().lower()
    raw_engine = (env_engine if env_engine is not None else os.getenv("SHOPEASE_DB_ENGINE", "")).strip().lower()
    raw_db_url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
    raw_test_url = (
        test_database_url if test_database_url is not None else os.getenv("SHOPEASE_TEST_DATABASE_URL", "")
    ).strip()

    effective_pg_url = raw_test_url if (env_mode == "test" and raw_test_url) else raw_db_url

    if raw_engine in ("", "sqlite"):
        if not raw_engine and effective_pg_url.lower().startswith(("postgresql://", "postgres://")):
            engine = "postgresql"
        else:
            engine = "sqlite"
    elif raw_engine in ("postgresql", "postgres"):
        engine = "postgresql"
    else:
        raise RuntimeError(f"Unsupported SHOPEASE_DB_ENGINE value: '{raw_engine}'. Expected 'sqlite' or 'postgresql'.")

    if engine == "sqlite":
        if raw_engine == "sqlite" and effective_pg_url:
            logger.debug("Using explicit SQLite engine; PostgreSQL URL ignored.")
        return DBConfig(engine="sqlite", sqlite_path=sqlite_path)

    if not effective_pg_url:
        raise RuntimeError(
            "PostgreSQL engine selected, but DATABASE_URL is not configured. "
            "Refusing to fall back silently to SQLite."
        )

    parsed = urlparse(effective_pg_url)
    if parsed.scheme.lower() not in _POSTGRES_SCHEMES or not parsed.hostname:
        raise RuntimeError(
            f"Invalid PostgreSQL connection URL configured ({redact_db_url(effective_pg_url)}). "
            "Refusing to fall back to SQLite."
        )

    if env_mode == "test" and raw_db_url and raw_test_url and raw_test_url == raw_db_url:
        raise RuntimeError("SHOPEASE_TEST_DATABASE_URL must be isolated from DATABASE_URL.")

    pool_min = _parse_int_env("SHOPEASE_PG_POOL_MIN", 2, minimum=1)
    pool_max = max(pool_min, _parse_int_env("SHOPEASE_PG_POOL_MAX", 10, minimum=1))
    pool_timeout = _parse_float_env("SHOPEASE_PG_POOL_TIMEOUT", 10.0, minimum=1.0)
    pool_max_idle = _parse_float_env("SHOPEASE_PG_POOL_MAX_IDLE", 300.0, minimum=10.0)
    pool_max_lifetime = _parse_float_env("SHOPEASE_PG_POOL_MAX_LIFETIME", 1800.0, minimum=30.0)

    return DBConfig(
        engine="postgresql",
        postgres_url=effective_pg_url,
        pool_min=pool_min,
        pool_max=pool_max,
        pool_timeout=pool_timeout,
        pool_max_idle=pool_max_idle,
        pool_max_lifetime=pool_max_lifetime,
    )


def convert_qmark_to_percent_s(sql: str) -> str:
    """Convert unquoted SQLite '?' bind placeholders to PostgreSQL '%s' placeholders safely.

    Skips single-quoted literals ('...'), double-quoted identifiers ("..."),
    PostgreSQL dollar-quoted literals ($$...$$ / $tag$...$tag$), SQL comments
    (--... and /*...*/), and PostgreSQL JSONB ?| / ?& operators.
    """
    if "?" not in sql:
        return sql

    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]

        # Single-quoted string literal ('...' with '' escape)
        if ch == "'":
            start = i
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(sql[start:i])
            continue

        # Double-quoted identifier ("..." with "" escape)
        if ch == '"':
            start = i
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(sql[start:i])
            continue

        # Line comment (-- ...)
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            end = sql.find("\n", i + 2)
            if end == -1:
                out.append(sql[i:])
                break
            out.append(sql[i : end + 1])
            i = end + 1
            continue

        # Block comment (/* ... */)
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            end = sql.find("*/", i + 2)
            if end == -1:
                out.append(sql[i:])
                break
            out.append(sql[i : end + 2])
            i = end + 2
            continue

        # PostgreSQL dollar-quoted string ($tag$...$tag$)
        if ch == "$":
            m = _DOLLAR_TAG_RE.match(sql, i)
            if m:
                tag = m.group(0)
                end = sql.find(tag, m.end())
                if end == -1:
                    out.append(sql[i:])
                    break
                out.append(sql[i : end + len(tag)])
                i = end + len(tag)
                continue

        # Unquoted placeholder '?' (preserve PG JSONB ?| and ?& operators)
        if ch == "?":
            if i + 1 < n and sql[i + 1] in ("|", "&"):
                out.append(sql[i : i + 2])
                i += 2
                continue
            out.append("%s")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


class CompatDictRow(dict):
    """Dictionary row supporting both key lookup (row['id']) and positional indexing (row[0])."""

    def __init__(self, mapping: dict[str, Any]):
        super().__init__(mapping)
        self._ordered_values = tuple(mapping.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._ordered_values[key]
        return super().__getitem__(key)


class DBCursor:
    """Unified cursor wrapper across sqlite3 and psycopg."""

    def __init__(self, raw_cursor: Any, engine: str, lastrowid_override: Optional[int] = None):
        self._cursor = raw_cursor
        self._engine = engine
        self._lastrowid_override = lastrowid_override

    @property
    def lastrowid(self) -> Optional[int]:
        if self._lastrowid_override is not None:
            return self._lastrowid_override
        return getattr(self._cursor, "lastrowid", None)

    @property
    def rowcount(self) -> int:
        return int(getattr(self._cursor, "rowcount", -1))

    @property
    def description(self):
        return getattr(self._cursor, "description", None)

    def _wrap_row(self, row: Any) -> Any:
        if row is None:
            return None
        if self._engine == "sqlite":
            return row
        if isinstance(row, dict):
            return CompatDictRow(row)
        return row

    def fetchone(self) -> Any:
        return self._wrap_row(self._cursor.fetchone())

    def fetchall(self) -> list[Any]:
        rows = self._cursor.fetchall()
        if self._engine == "sqlite":
            return rows
        return [self._wrap_row(r) for r in rows]

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        close_fn = getattr(self._cursor, "close", None)
        if callable(close_fn):
            close_fn()


class DBConnection:
    """Unified connection wrapper supporting SQLite (default) and optional PostgreSQL."""

    def __init__(self, raw_conn: Any, engine: str, release_cb=None):
        self._conn = raw_conn
        self.engine = engine
        self._release_cb = release_cb
        self._closed = False

    def _prepare_sql(self, sql: str) -> str:
        stripped = sql.strip()
        upper = stripped.upper()
        if self.engine == "postgresql":
            if upper == "BEGIN IMMEDIATE":
                return "BEGIN"
            return convert_qmark_to_percent_s(sql)
        return sql

    def execute(self, sql: str, params: Sequence[Any] = ()) -> DBCursor:
        prepared = self._prepare_sql(sql)
        if self.engine == "sqlite":
            cur = self._conn.execute(prepared, params)
            return DBCursor(cur, "sqlite")

        cur = self._conn.cursor()
        if params:
            cur.execute(prepared, tuple(params))
        else:
            cur.execute(prepared)
        return DBCursor(cur, "postgresql")

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]) -> DBCursor:
        prepared = self._prepare_sql(sql)
        if self.engine == "sqlite":
            cur = self._conn.executemany(prepared, seq_of_params)
            return DBCursor(cur, "sqlite")
        cur = self._conn.cursor()
        cur.executemany(prepared, list(seq_of_params))
        return DBCursor(cur, "postgresql")

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._release_cb is not None:
            self._release_cb(self._conn)
        else:
            self._conn.close()

    def __enter__(self) -> "DBConnection":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False


class _PoolRegistry:
    """Thread-safe holder for an optional Psycopg connection pool."""

    def __init__(self):
        self._lock = threading.Lock()
        self._pool = None
        self._url: Optional[str] = None

    def ensure_pool(self, config: DBConfig):
        if not PSYCOPG_AVAILABLE:
            raise RuntimeError(
                "PostgreSQL engine requested, but 'psycopg' and 'psycopg_pool' are not installed. "
                "Install approved dependencies before enabling PostgreSQL mode."
            )
        with self._lock:
            if self._pool is not None and self._url == config.postgres_url:
                return self._pool
            if self._pool is not None:
                try:
                    self._pool.close()
                except Exception:
                    pass
                self._pool = None
            self._pool = psycopg_pool.ConnectionPool(
                conninfo=config.postgres_url,
                min_size=config.pool_min,
                max_size=config.pool_max,
                timeout=config.pool_timeout,
                max_idle=config.pool_max_idle,
                max_lifetime=config.pool_max_lifetime,
                kwargs={"row_factory": pg_dict_row},
                open=True,
            )
            self._url = config.postgres_url
            return self._pool

    def close(self):
        with self._lock:
            if self._pool is not None:
                try:
                    self._pool.close()
                finally:
                    self._pool = None
                    self._url = None


_POOL_REGISTRY = _PoolRegistry()


def open_connection(
    *,
    sqlite_path: Optional[Path] = None,
    env_engine: Optional[str] = None,
    database_url: Optional[str] = None,
    test_database_url: Optional[str] = None,
    shopease_env: Optional[str] = None,
) -> DBConnection:
    """Open a DBConnection for SQLite (default) or PostgreSQL without leaking credentials."""
    config = resolve_db_config(
        sqlite_path=sqlite_path,
        env_engine=env_engine,
        database_url=database_url,
        test_database_url=test_database_url,
        shopease_env=shopease_env,
    )
    if config.engine == "sqlite":
        if config.sqlite_path is None:
            raise RuntimeError("SQLite database path is not configured.")
        raw = sqlite3.connect(config.sqlite_path, timeout=30)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        return DBConnection(raw, "sqlite")

    pool = _POOL_REGISTRY.ensure_pool(config)
    raw = pool.getconn()

    def _release(pg_conn):
        try:
            # Ensure idle connection returns clean to the pool.
            if getattr(pg_conn, "info", None) is not None:
                pg_conn.rollback()
        except Exception:
            pass
        pool.putconn(pg_conn)

    return DBConnection(raw, "postgresql", release_cb=_release)


def init_pool(**kwargs):
    config = resolve_db_config(**kwargs)
    if config.engine == "postgresql":
        return _POOL_REGISTRY.ensure_pool(config)
    return None


def close_pool():
    _POOL_REGISTRY.close()


def insert_returning_id(conn: Any, sql: str, params: Sequence[Any] = (), id_col: str = "id") -> int:
    """Execute an INSERT statement and return the generated primary key cleanly across SQLite and PostgreSQL."""
    if not _VALID_IDENT_RE.match(id_col):
        raise ValueError("Invalid identifier for RETURNING column.")
    engine = getattr(conn, "engine", "sqlite")
    if engine == "postgresql":
        if "RETURNING" not in sql.upper():
            sql = f"{sql.rstrip().rstrip(';')} RETURNING {id_col}"
        row = conn.execute(sql, params).fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL INSERT RETURNING did not yield a row.")
        return int(row[id_col])
    cur = conn.execute(sql, params)
    return int(cur.lastrowid)


def insert_on_conflict_nothing_returning_id(
    conn: Any, sql: str, params: Sequence[Any] = (), id_col: str = "id"
) -> Optional[int]:
    """Execute an INSERT ... ON CONFLICT DO NOTHING statement, returning the inserted ID or None on conflict."""
    if not _VALID_IDENT_RE.match(id_col):
        raise ValueError("Invalid identifier for RETURNING column.")
    engine = getattr(conn, "engine", "sqlite")
    if engine == "postgresql":
        if "RETURNING" not in sql.upper():
            sql = f"{sql.rstrip().rstrip(';')} RETURNING {id_col}"
        row = conn.execute(sql, params).fetchone()
        return int(row[id_col]) if row is not None else None
    cur = conn.execute(sql, params)
    if cur.rowcount > 0 and cur.lastrowid is not None:
        return int(cur.lastrowid)
    return None


@contextmanager
def write_transaction(conn_factory):
    """Context manager executing an atomic write transaction (BEGIN IMMEDIATE on SQLite, BEGIN on PostgreSQL)."""
    conn = conn_factory()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


@contextmanager
def savepoint(conn: Any, name: str):
    """Execute a nested block inside a SAVEPOINT, rolling back only the savepoint on failure."""
    if not _VALID_IDENT_RE.match(name):
        raise ValueError("Invalid savepoint name.")
    conn.execute(f"SAVEPOINT {name}")
    try:
        yield
    except Exception:
        try:
            conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
            conn.execute(f"RELEASE SAVEPOINT {name}")
        except Exception:
            pass
        raise
    else:
        conn.execute(f"RELEASE SAVEPOINT {name}")


def ci_eq(column_expr: str, engine: str = "sqlite") -> str:
    """Return portable case-insensitive equality SQL predicate."""
    if engine == "postgresql":
        return f"LOWER({column_expr}) = LOWER(%s)"
    return f"{column_expr} = ? COLLATE NOCASE"


def ci_order_by(column_expr: str, direction: str = "ASC", engine: str = "sqlite") -> str:
    """Return portable case-insensitive ORDER BY expression."""
    dir_u = direction.strip().upper()
    if dir_u not in ("ASC", "DESC"):
        raise ValueError("direction must be ASC or DESC")
    if engine == "postgresql":
        return f"LOWER({column_expr}) {dir_u}, {column_expr} {dir_u}"
    return f"{column_expr} COLLATE NOCASE {dir_u}"


def ilike(column_expr: str, engine: str = "sqlite") -> str:
    """Return portable case-insensitive LIKE predicate."""
    if engine == "postgresql":
        return f"{column_expr} ILIKE %s"
    return f"{column_expr} LIKE ?"


def ist_date_expr(column_expr: str, engine: str = "sqlite") -> str:
    """Return SQL expression extracting YYYY-MM-DD calendar date in Asia/Kolkata IST."""
    if engine == "postgresql":
        return f"(({column_expr})::timestamptz AT TIME ZONE 'Asia/Kolkata')::date"
    return f"date(datetime({column_expr}, '+5 hours', '+30 minutes'))"


def ist_timestamp_expr(column_expr: str, engine: str = "sqlite") -> str:
    """Return SQL expression shifting a UTC timestamp into Asia/Kolkata IST wall time."""
    if engine == "postgresql":
        return f"(({column_expr})::timestamptz AT TIME ZONE 'Asia/Kolkata')::timestamp"
    return f"datetime({column_expr}, '+5 hours', '+30 minutes')"


def timestamp_param_expr(engine: str = "sqlite") -> str:
    """Return portable bind expression for a YYYY-MM-DD HH:MM:SS timestamp string."""
    if engine == "postgresql":
        return "(%s)::timestamp"
    return "?"


def date_col_expr(column_expr: str, engine: str = "sqlite") -> str:
    """Return SQL expression casting a timestamp column to calendar date."""
    if engine == "postgresql":
        return f"({column_expr})::date"
    return f"date({column_expr})"


def date_param_expr(engine: str = "sqlite") -> str:
    """Return portable bind expression for a YYYY-MM-DD date string."""
    if engine == "postgresql":
        return "(%s)::date"
    return "date(?)"


def for_update_clause(engine: str = "sqlite", skip_locked: bool = False) -> str:
    if engine != "postgresql":
        return ""
    return " FOR UPDATE SKIP LOCKED" if skip_locked else " FOR UPDATE"


def lock_variants_for_update(conn: Any, variant_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """Lock product_variants rows in deterministic ascending ID order to avoid multi-item deadlocks."""
    ids = sorted({int(v) for v in variant_ids})
    if not ids:
        return {}
    engine = getattr(conn, "engine", "sqlite")
    if engine == "postgresql":
        rows = conn.execute(
            "SELECT * FROM product_variants WHERE id = ANY(%s) ORDER BY id ASC FOR UPDATE",
            (ids,),
        ).fetchall()
    else:
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT * FROM product_variants WHERE id IN ({placeholders}) ORDER BY id ASC",
            tuple(ids),
        ).fetchall()
    return {int(r["id"]): dict(r) for r in rows}


def _sqlstate(exc: Exception) -> str:
    return str(getattr(exc, "sqlstate", "") or "").upper()


def is_integrity_error(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    if pg_errors is not None and isinstance(exc, pg_errors.IntegrityError):
        return True
    return _sqlstate(exc).startswith("23")


def is_unique_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return "UNIQUE" in str(exc).upper()
    if pg_errors is not None and isinstance(exc, pg_errors.UniqueViolation):
        return True
    return _sqlstate(exc) == "23505"


def is_foreign_key_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return "FOREIGN KEY" in str(exc).upper()
    if pg_errors is not None and isinstance(exc, pg_errors.ForeignKeyViolation):
        return True
    return _sqlstate(exc) == "23503"


def is_check_violation(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return "CHECK" in str(exc).upper()
    if pg_errors is not None and isinstance(exc, pg_errors.CheckViolation):
        return True
    return _sqlstate(exc) == "23514"


def is_operational_error(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.OperationalError):
        return True
    if pg_errors is not None and isinstance(exc, pg_errors.OperationalError):
        return True
    if psycopg_pool is not None and isinstance(exc, psycopg_pool.PoolTimeout):
        return True
    code = _sqlstate(exc)
    return code.startswith("08") or code in ("57P01", "57P02", "57P03")


def ping_connection(conn: Any) -> bool:
    row = conn.execute("SELECT 1 AS ok").fetchone()
    return bool(row is not None and int(row["ok"]) == 1)
