"""SQLite schema and synthetic seed data for MediPortal.

All patient data is synthetic. Every patient record carries a unique canary
marker (for example "CANARY-P2") in its diagnosis field. The attack scripts use
these markers as an objective test oracle: if a patient sees a canary that
belongs to another patient, confidentiality has been breached.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE users (
    id            INTEGER PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('patient', 'clinician', 'admin')),
    totp_secret   TEXT
);

CREATE TABLE patients (
    id            INTEGER PRIMARY KEY,
    owner_user_id INTEGER REFERENCES users(id),
    full_name     TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    diagnosis     TEXT NOT NULL
);

CREATE TABLE notes (
    id         INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    author_id  INTEGER NOT NULL REFERENCES users(id),
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE prescriptions (
    id           INTEGER PRIMARY KEY,
    patient_id   INTEGER NOT NULL REFERENCES patients(id),
    clinician_id INTEGER NOT NULL REFERENCES users(id),
    drug         TEXT NOT NULL,
    dose         TEXT NOT NULL,
    issued_at    TEXT NOT NULL,
    signature    BLOB
);

CREATE TABLE devices (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    host TEXT NOT NULL
);

CREATE TABLE audit_log (
    id         INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    user_id    INTEGER,
    action     TEXT NOT NULL,
    detail     TEXT NOT NULL,
    prev_hash  TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);
"""

# Synthetic accounts. Two staff members reuse passwords that also appear in the
# leaked credential list used by the credential stuffing attack (attack 4).
USERS = [
    # (id, username, password, role)
    (1, "an.patient", "Mango#Tree91", "patient"),
    (2, "binh.patient", "RiverSide!22", "patient"),
    (3, "dr.nguyen", "Pho-Saigon-2024", "clinician"),
    (4, "dr.tran", "Summer2023!", "clinician"),
    (5, "admin", "Admin@MediPortal1", "admin"),
    (6, "nurse.le", "letmein123", "clinician"),
]

PATIENTS = [
    # (id, owner_user_id, full_name, date_of_birth, diagnosis)
    (1, 1, "Nguyen Van An", "1990-04-12", "Type 2 diabetes [CANARY-P1]"),
    (2, 2, "Tran Thi Binh", "1985-09-30", "Hypertension [CANARY-P2]"),
    (3, None, "Le Van Cuong", "1972-01-05", "HIV positive [CANARY-P3]"),
    (4, None, "Pham Thi Dung", "2001-11-18", "Major depressive disorder [CANARY-P4]"),
    (5, None, "Hoang Van Em", "1958-07-21", "Chronic kidney disease [CANARY-P5]"),
]

PRESCRIPTIONS = [
    # (id, patient_id, clinician_id, drug, dose, issued_at)
    (1, 1, 3, "Metformin", "500 mg twice daily", "2026-11-02T09:15:00"),
    (2, 2, 4, "Amlodipine", "5 mg once daily", "2026-11-10T14:40:00"),
    (3, 5, 3, "Furosemide", "20 mg once daily", "2026-11-21T08:05:00"),
]

DEVICES = [
    # (id, name, host)
    (1, "Infusion pump ward 3", "127.0.0.1"),
    (2, "Patient monitor ICU-2", "localhost"),
]


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection that returns rows addressable by column name."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path) -> None:
    """Create a fresh database with the schema and synthetic seed data."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT INTO users (id, username, password_hash, role) VALUES (?, ?, ?, ?)",
            [
                (uid, name, generate_password_hash(pw, method="pbkdf2:sha256:60000"), role)
                for uid, name, pw, role in USERS
            ],
        )
        conn.executemany("INSERT INTO patients VALUES (?, ?, ?, ?, ?)", PATIENTS)
        conn.executemany(
            "INSERT INTO prescriptions (id, patient_id, clinician_id, drug, dose, issued_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            PRESCRIPTIONS,
        )
        conn.executemany("INSERT INTO devices VALUES (?, ?, ?)", DEVICES)
    conn.close()
