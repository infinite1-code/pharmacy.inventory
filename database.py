
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "/tmp/pharmatrack.db"


def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db():
    with get_db() as db:

        db.execute("""
            CREATE TABLE IF NOT EXISTS drugs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                generic_name TEXT,
                brand_name TEXT,
                category TEXT,
                strength TEXT,
                dosage_form TEXT,
                description TEXT
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                drug_id INTEGER NOT NULL,
                batch_number TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                supplier TEXT,
                date_received TEXT,
                expiry_date TEXT NOT NULL,
                storage_conditions TEXT,

                FOREIGN KEY (drug_id)
                REFERENCES drugs(id)
                ON DELETE CASCADE
            )
        """)

        db.commit()


def get_all_drugs():
    with get_db() as db:
        return db.execute("""
            SELECT
                drugs.*,
                COALESCE(SUM(batches.quantity), 0) AS total_stock,
                COUNT(batches.id) AS batch_count
            FROM drugs
            LEFT JOIN batches ON drugs.id = batches.drug_id
            GROUP BY drugs.id
            ORDER BY drugs.name ASC
        """).fetchall()


def get_drug(drug_id):
    with get_db() as db:
        return db.execute(
            "SELECT * FROM drugs WHERE id = ?",
            (drug_id,)
        ).fetchone()


def get_batches(drug_id):
    with get_db() as db:
        return db.execute("""
            SELECT * FROM batches
            WHERE drug_id = ?
            ORDER BY expiry_date ASC
        """, (drug_id,)).fetchall()


def get_all_batches():
    with get_db() as db:
        return db.execute("""
            SELECT batches.*, drugs.name AS drug_name
            FROM batches
            JOIN drugs ON batches.drug_id = drugs.id
            ORDER BY drugs.name, batches.expiry_date
        """).fetchall()
        
