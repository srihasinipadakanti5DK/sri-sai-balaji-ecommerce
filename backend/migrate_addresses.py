
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "shopease.db"

def migrate_addresses():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        conn.execute("BEGIN IMMEDIATE")

        columns = {
            row[1]
            for row in conn.execute("PRAGMA table_info(addresses)")
        }

        if "line1" in columns and "created_at" in columns:
            print("Addresses table is already updated.")
            conn.rollback()
            return

        conn.execute("""
            CREATE TABLE addresses_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                line1 TEXT NOT NULL,
                line2 TEXT,
                city TEXT NOT NULL,
                state TEXT NOT NULL,
                postal_code TEXT NOT NULL,
                country TEXT NOT NULL DEFAULT 'India',
                is_default INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id)
                    REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        if "address_line" in columns:
            conn.execute("""
                INSERT INTO addresses_new (
                    id, user_id, full_name, phone, line1,
                    line2, city, state, postal_code,
                    country, is_default
                )
                SELECT
                    id, user_id, full_name, phone, address_line,
                    NULL, city, state, postal_code,
                    country, is_default
                FROM addresses
            """)

        conn.execute("DROP TABLE addresses")
        conn.execute("ALTER TABLE addresses_new RENAME TO addresses")

        conn.commit()
        print("SUCCESS: Addresses table migrated successfully.")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    migrate_addresses()
