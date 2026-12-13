
import turso_serverless


# ==========================================
# TURSO DATABASE CONFIGURATION
# ==========================================

DATABASE_URL = "libsql://pharmatrack-infinite1-code.aws-ap-northeast-1.turso.io"

AUTH_TOKEN = "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJhIjoicnciLCJpYXQiOjE3OTcxOTQ1NDgsImlkIjoiMDFhMjcxMjQtMzUwMS03YzZiLTk0ZmYtNzc3ODUxNTY2MjIyIiwia2lkIjoiOEFKeGw0Y1hDNW0xTkktd2RWam9GdTdmMXIzLTYweUN3aHMyR090N0s5dyIsInJpZCI6ImRhZjQ2NjJjLWVmNzctNGFmZS04MTExLTJiMTVjNGM3N2U4NCJ9.xuG29Bue9N9bt9qsA2cHXm6CmG0cUnh2ESH4h2iK6UCZ_7QpC2WEjjHa78h3panVsCU_iFmchMLbZZNED98iAw"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db():
    db = turso_serverless.connect(
        DATABASE_URL,
        auth_token=AUTH_TOKEN
    )

    db.execute("PRAGMA foreign_keys = ON")

    return db


# ==========================================
# RESULT CONVERSION
# ==========================================

def fetch_all(cursor):
    columns = [column[0] for column in cursor.description]
    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


def fetch_one(cursor):
    row = cursor.fetchone()

    if row is None:
        return None

    columns = [column[0] for column in cursor.description]

    return dict(zip(columns, row))


# ==========================================
# INITIALIZE DATABASE
# ==========================================

def init_db():

    db = get_db()

    try:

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

    finally:
        db.close()


# ==========================================
# GET ALL DRUGS
# ==========================================

def get_all_drugs():

    db = get_db()

    try:

        cursor = db.execute("""
            SELECT
                drugs.*,
                COALESCE(SUM(batches.quantity), 0) AS total_stock,
                COUNT(batches.id) AS batch_count
            FROM drugs
            LEFT JOIN batches ON drugs.id = batches.drug_id
            GROUP BY drugs.id
            ORDER BY drugs.name ASC
        """)

        return fetch_all(cursor)

    finally:
        db.close()


# ==========================================
# GET ONE DRUG
# ==========================================

def get_drug(drug_id):

    db = get_db()

    try:

        cursor = db.execute(
            "SELECT * FROM drugs WHERE id = ?",
            (drug_id,)
        )

        return fetch_one(cursor)

    finally:
        db.close()


# ==========================================
# GET BATCHES FOR A DRUG
# ==========================================

def get_batches(drug_id):

    db = get_db()

    try:

        cursor = db.execute("""
            SELECT * FROM batches
            WHERE drug_id = ?
            ORDER BY expiry_date ASC
        """, (drug_id,))

        return fetch_all(cursor)

    finally:
        db.close()


# ==========================================
# GET ALL BATCHES
# ==========================================

def get_all_batches():

    db = get_db()

    try:

        cursor = db.execute("""
            SELECT batches.*, drugs.name AS drug_name
            FROM batches
            JOIN drugs ON batches.drug_id = drugs.id
            ORDER BY drugs.name, batches.expiry_date
        """)

        return fetch_all(cursor)

    finally:
        db.close()
        

