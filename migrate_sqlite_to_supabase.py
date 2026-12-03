"""
Pindahkan seluruh data SQLite lama ke Supabase PostgreSQL.
Jalankan dari folder proyek setelah DATABASE_URL tersedia di file .env.
Script ini TIDAK menghapus atau mengubah file roblox_bulk.db.
"""
import os
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
DB_PATH = Path(os.environ.get("DB_PATH", BASE_DIR / "roblox_bulk.db"))

TABLES = [
    "server_meta",
    "users",
    "sessions",
    "scan_history",
    "scan_results",
    "user_settings",
]
ID_TABLES = ["users", "sessions", "scan_history", "scan_results"]


def main():
    if not DATABASE_URL:
        raise SystemExit("DATABASE_URL belum ada. Periksa file .env.")
    if not DB_PATH.exists():
        raise SystemExit(f"Database SQLite tidak ditemukan: {DB_PATH}")

    source = sqlite3.connect(str(DB_PATH))
    source.row_factory = sqlite3.Row

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as target:
        # Hindari data ganda jika script tidak sengaja dijalankan dua kali.
        for table in TABLES:
            if table == "server_meta":
                continue
            count = target.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
            if count:
                raise SystemExit(
                    f"Tabel Supabase '{table}' sudah berisi {count} baris. "
                    "Migrasi dihentikan agar data tidak tertimpa/ganda."
                )

        copied = {}
        with target.transaction():
            for table in TABLES:
                rows = source.execute(f"SELECT * FROM {table}").fetchall()
                copied[table] = len(rows)
                if not rows:
                    continue

                columns = rows[0].keys()
                column_sql = ", ".join(f'"{column}"' for column in columns)
                placeholders = ", ".join(["%s"] * len(columns))
                query = f'INSERT INTO "{table}" ({column_sql}) VALUES ({placeholders})'
                values = [tuple(row[column] for column in columns) for row in rows]

                if table == "server_meta":
                    query += " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"
                with target.cursor() as cursor:
                    cursor.executemany(query, values)

            # Reset auto-increment sequences after inserting explicit old IDs.
            for table in ID_TABLES:
                target.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence(%s, 'id'),
                        COALESCE((SELECT MAX(id) FROM {table}), 1),
                        (SELECT MAX(id) IS NOT NULL FROM {table})
                    )
                    """,
                    (table,),
                )

    source.close()
    print("Migrasi selesai. Data SQLite lama tetap aman/tidak dihapus.")
    for table, count in copied.items():
        print(f"- {table}: {count} baris")


if __name__ == "__main__":
    main()
