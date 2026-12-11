# Phase 8.2 — Phase D: PostgreSQL Database Adapter Design

**Project:** Sri Sai Balaji Kirana and General Stores (`C:\Users\sudha\ShopEase`)  
**Recommended Strategy:** **Psycopg 3 (`psycopg[binary]` + `psycopg_pool`) + Small Compatibility Layer** (`backend/db_adapter.py` wrapped by `backend/database.py`), keeping SQLite intact for local/isolated tests.  
**Status:** **DESIGN SPECIFICATION ONLY** *(Do not implement without explicit Phase 8.2 code & dependency approval.)*

---

## 1. Design Goals & Constraints
- Retain existing plain SQL readability (`main.py`, `database.py`, `notifications.py`) without rewriting 420+ query sites into an ORM.
- Never silently weaken concurrency (`BEGIN IMMEDIATE` -> explicit `BEGIN` + `FOR UPDATE` row locks / atomic `ON CONFLICT` / `SKIP LOCKED`).
- Never blindly regex-replace `?` inside SQL string literals (use a proper SQL lexer/scanner that ignores `'...'`, `"..."`, and `--` / `/* ... */` comments!).
- Keep `sqlite3` fully functional for isolated tests and local file inspection, and isolate PostgreSQL tests strictly to disposable databases.

---

## 2. Engine Detection & Configuration (`15-Point Adapter Architecture`)

1. **Engine Selection (`get_db_engine()`):**
   - Inspect `DATABASE_URL` (`postgresql://` / `postgres://`) vs `SHOPEASE_DB_PATH` (SQLite path).
   - **Strict Guard:** If `SHOPEASE_ENV == "production"`, refuse local SQLite fallback unless explicitly overridden for maintenance; if `SHOPEASE_ENV == "test"`, allow SQLite temp DB **or** a dedicated `SHOPEASE_TEST_DATABASE_URL` (refusing any URL/path matching production!).
2. **Connection Pool Lifecycle (Startup / Shutdown):**
   - On FastAPI `startup`: open `psycopg_pool.ConnectionPool(conninfo=DATABASE_URL, min_size=2, max_size=10, kwargs={"row_factory": psycopg.rows.dict_row})` (sized safely for Render/Neon single-worker limits; configurable via `SHOPEASE_PG_POOL_MIN` / `MAX`).
   - On FastAPI `shutdown`: call `pool.close()` cleanly for graceful shutdown.
3. **Connection Acquisition & Release (`get_connection()`):**
   - Returns a unified `DBConnection` context manager (`__enter__` / `__exit__` / `close()`).
   - On PostgreSQL: borrows a pooled connection (`pool.getconn()`), ensures clean rollback if uncommitted on exit/exception, and returns it to the pool (`pool.putconn()`).
   - On SQLite: opens `sqlite3.connect(DB_PATH, timeout=30)` with `row_factory = sqlite3.Row` and `PRAGMA foreign_keys = ON`.
4. **Placeholder Conversion (`translate_placeholders(sql)`):**
   - Character-by-character SQL scanner (state machine skipping `'...'` single-quoted literals with `''` escapes, `"..."` double-quoted identifiers, `--` line comments, and `/*...*/` block comments) converting unquoted `?` -> `%s` **only** when `engine == "postgresql"`.
5. **Result Row Access (`DictRow` Compatibility):**
   - Codebase accesses rows BOTH by column name (`row["id"]`) and occasionally by index (`row[0]` in `COUNT(*)` / `last_seq` at `database.py:1500`!).
   - Provide a thin `CompatRow(dict)` or tuple-preserving dict wrapper (or update the ~12 `fetchone()[0]` sites to named aliases like `SELECT COUNT(*) AS cnt` / `row["cnt"]`) so `row["col"]` works identically in both engines! Updating `fetchone()[0]` to named columns (`AS cnt` / `row["last_seq"]`) is cleaner and safer than hybrid row objects.
6. **Generated ID Retrieval (`RETURNING id` vs `lastrowid`):**
   - `execute_insert(conn, sql, params)` (or `execute()` helper): on PostgreSQL, appends `RETURNING id` (if not already present) and reads the returned `id` into `{"lastrowid": new_id, "rowcount": cur.rowcount}`; on SQLite, returns `{"lastrowid": cur.lastrowid, "rowcount": cur.rowcount}`.
   - Explicit `conn.execute("INSERT ... RETURNING id", params)` helper (`insert_returning_id(conn, sql, params)`) replaces raw `cur = conn.execute(...); pid = cur.lastrowid` at the 18 `.lastrowid` call sites!
7. **Transaction Boundaries (`begin_write_tx(conn)` / `begin_immediate` Replacement):**
   - On SQLite: executes `BEGIN IMMEDIATE`.
   - On PostgreSQL: starts `BEGIN` (read-committed transaction) **paired with explicit row locks (`lock_rows_for_update`)** on contended tables (`product_variants`, `orders`, `payments`, `refunds`, `discounts`, `document_sequences`, `notification_outbox`).
   - Do **not** blindly map `BEGIN IMMEDIATE` to a bare `BEGIN` without adding the row locks audited in Phase C!
8. **Nested Transactions & Savepoints:**
   - Helper `savepoint(conn, name)`: wraps `SAVEPOINT {name}` / `RELEASE SAVEPOINT {name}` / `ROLLBACK TO SAVEPOINT {name}` identically across SQLite and PostgreSQL (critical for `enqueue_notification()` so notification failures never abort order/payment transactions, especially in Postgres where any unhandled SQL exception aborts the outer transaction unless rolled back to a savepoint!).
9. **Dialect SQL Helpers (Explicit & Readable):**
   - `sql_case_insensitive_eq(col)` -> `{col} = ? COLLATE NOCASE` (SQLite) vs `LOWER({col}) = LOWER(%s)` (PostgreSQL).
   - `sql_ilike(col)` -> `{col} LIKE ?` (SQLite) vs `{col} ILIKE %s` (PostgreSQL).
   - `sql_ist_date(col)` -> `date(datetime({col}, '+5 hours', '+30 minutes'))` (SQLite) vs `(({col})::timestamptz AT TIME ZONE 'Asia/Kolkata')::date` (PostgreSQL).
   - `sql_for_update(sql)` -> `sql` (SQLite) vs `sql + " FOR UPDATE"` (PostgreSQL).
   - `sql_for_update_skip_locked(sql)` -> `sql` (SQLite) vs `sql + " FOR UPDATE SKIP LOCKED"` (PostgreSQL).
10. **Error Mapping (`is_unique_violation(exc)`, `is_fk_violation(exc)`, `is_check_violation(exc)`):**
    - Maps `sqlite3.IntegrityError` and `psycopg.errors.UniqueViolation` / `ForeignKeyViolation` / `CheckViolation` cleanly without leaking SQL text or connection strings in HTTP error responses.
11. **Connection Failure & Pool Exhaustion Handling:**
    - Catch `psycopg.OperationalError` / `psycopg_pool.PoolTimeout`, log error metadata (never `DATABASE_URL` password!), and return `HTTP 503 Service Unavailable`.
    - Health check (`GET /api/health` + readiness probe): executes lightweight `SELECT 1`.
12. **SQLite-Specific vs PostgreSQL-Specific Initialization:**
    - SQLite: `init_db()` runs `PRAGMA journal_mode = WAL`, `PRAGMA table_info`, `CREATE TABLE IF NOT EXISTS`, and `ALTER TABLE`.
    - PostgreSQL: schema managed by clean versioned SQL DDL (`schema_migrations` table + forward-only `.sql` migrations) instead of runtime `PRAGMA` introspection; `init_db()` on PG verifies connection & schema presence (or runs idempotent DDL in disposable test mode).
13. **Test Database Isolation:**
    - SQLite tests keep using `tempfile.gettempdir()` (`SHOPEASE_DB_PATH`).
    - PostgreSQL tests connect via `SHOPEASE_TEST_DATABASE_URL` to a separate disposable schema (`CREATE SCHEMA test_<uuid>`) or disposable DB, dropping/cleaning up in `tearDownClass`.

---

## 3. Representative Proposed Adapter API Examples

```python
# Proposed interface in backend/db_adapter.py (sketch — not yet implemented)

# 1. SELECT (portable parameter placeholder conversion via scanner)
user = db.fetch_one(
    f"SELECT id, name, email, role FROM users WHERE {db.ci_eq('email')}",
    (email,),
)

# 2. INSERT with generated ID
new_id = db.insert_returning_id(
    conn,
    "INSERT INTO orders(order_number, user_id, total) VALUES(?, ?, ?)",
    (order_number, user_id, total),
)
# SQLite executes INSERT and reads cursor.lastrowid
# PostgreSQL executes: INSERT INTO orders(order_number, user_id, total) VALUES(%s, %s, %s) RETURNING id

# 3. UPDATE & DELETE
affected = db.execute_in_tx(
    conn,
    "UPDATE orders SET payment_status=? WHERE id=? AND payment_status<>?",
    ("failed", order_id, "paid"),
)  # returns rowcount

# 4. executemany
db.executemany(
    conn,
    "INSERT INTO notification_templates(template_key, channel, category, subject, body, is_active) "
    "VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT (template_key, channel) DO NOTHING",
    template_rows,
)  # Note: ON CONFLICT DO NOTHING works in BOTH SQLite >=3.24 and PostgreSQL!

# 5. Transaction context + 6. Savepoint + 7. IntegrityError mapping
with db.transaction() as conn:  # SQLite: BEGIN IMMEDIATE; PG: BEGIN
    with db.savepoint(conn, "notif_sp"):
        try:
            db.execute_in_tx(conn, "INSERT INTO notifications(..., idempotency_key) VALUES(..., ?)", (...))
        except Exception as exc:
            if db.is_unique_violation(exc):
                pass  # Rolled back to notif_sp automatically; outer order tx stays valid!
            else:
                raise

# 8. Concurrent inventory deduction (sorted row locking prevents deadlocks)
with db.transaction() as conn:
    vid_list = sorted({item["variant_id"] for item in items})
    locked = db.lock_variants_for_update(conn, vid_list)
    # SQLite: SELECT id, stock, is_active FROM product_variants WHERE id IN (...)
    # PostgreSQL: SELECT id, stock, is_active FROM product_variants WHERE id = ANY(%s) ORDER BY id FOR UPDATE
    for item in items:
        if locked[item["variant_id"]]["stock"] < item["quantity"]:
            raise HTTPException(status_code=409, detail="Insufficient stock")
    # Atomic update + stock_movements ledger insert
```

*(Notice a key SQLite/PostgreSQL win: `ON CONFLICT ... DO NOTHING` works in **both** modern SQLite `3.24+` and PostgreSQL! So converting `INSERT OR IGNORE` -> `ON CONFLICT DO NOTHING` makes those 20 statements 100% portable without runtime dialect branching!)*
