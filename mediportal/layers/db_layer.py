"""Database layer controls (Week 6).

Controls:
    * parameterised queries: user input is bound as data and can never change
      the structure of an SQL statement                          (attack 1)
    * read-only connections for read-only features, so even a successful
      injection in a search could not modify data                (attack 1)
    * a trigger that keeps clinical notes plain text, so stored markup can
      never reach a browser                                      (attack 2)
    * append-only prescriptions: UPDATE and DELETE are refused, and so is an
      INSERT that reuses an existing id. Without that third trigger,
      INSERT OR REPLACE would delete the old row without firing the DELETE
      trigger (SQLite fires DELETE triggers on REPLACE only when
      recursive_triggers is on). Corrections must be issued as new
      prescriptions                                              (attack 5)

The triggers model a least-privilege database design: the portal and its
staff hold data manipulation rights only, while changing the schema requires a
separate administrative role.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

HARDENING_SQL = """
CREATE TRIGGER IF NOT EXISTS notes_plain_text
BEFORE INSERT ON notes
WHEN NEW.body GLOB '*[<>]*'
BEGIN
    SELECT RAISE(ABORT, 'clinical notes must be plain text');
END;

CREATE TRIGGER IF NOT EXISTS prescriptions_no_update
BEFORE UPDATE ON prescriptions
BEGIN
    SELECT RAISE(ABORT, 'prescriptions are append-only');
END;

CREATE TRIGGER IF NOT EXISTS prescriptions_no_delete
BEFORE DELETE ON prescriptions
BEGIN
    SELECT RAISE(ABORT, 'prescriptions are append-only');
END;

CREATE TRIGGER IF NOT EXISTS prescriptions_no_replace
BEFORE INSERT ON prescriptions
WHEN EXISTS (SELECT 1 FROM prescriptions WHERE id = NEW.id)
BEGIN
    SELECT RAISE(ABORT, 'prescriptions are append-only');
END;
"""


def harden_schema(conn: sqlite3.Connection) -> None:
    """Install the integrity triggers."""
    conn.executescript(HARDENING_SQL)
    conn.commit()


def connect_read_only(db_path: Path) -> sqlite3.Connection:
    """Open the database in read-only mode."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def search_patients(
    conn: sqlite3.Connection, user_id: int, role: str, term: str
) -> list[sqlite3.Row]:
    """Patient search with bound parameters instead of string concatenation."""
    sql = "SELECT id, full_name, date_of_birth, diagnosis FROM patients WHERE full_name LIKE ?"
    params: list[object] = [f"%{term}%"]
    if role == "patient":
        sql += " AND owner_user_id = ?"
        params.append(user_id)
    return conn.execute(sql, params).fetchall()
