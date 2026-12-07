"""Review checks: weaknesses found in a code review after the first measured run.

The block matrix (run_evaluation.py) only contains the 20 fixed payloads per
attack. A code review after the first run (1 December 2026) found five
weaknesses that those payload sets do not cover. Four of them were fixed
afterwards; this script shows the current state of all five, plus a breakdown
of where the data layer's latency comes from.

    1. DB layer, attack 5: INSERT OR REPLACE bypassed the append-only
       triggers                                   -> fixed (third trigger)
    2. DATA layer, attack 1: only the diagnosis column is protected
                                                  -> open, design limitation
    3. DATA layer: an insider could recompute the unkeyed audit hash chain
                                                  -> fixed (HMAC-SHA256)
    4. APP layer, attack 4: a successful login reset the per-address throttle
                                                  -> fixed (no reset, plus a
                                                     per-account limit)
    5. APP layer: a TOTP code was accepted more than once
                                                  -> fixed (last step stored)
    6. Latency: cost of decryption, signature check and audit write

[WEAK] means the weakness is present, [ok  ] that the check passes.
The state before the fixes is recorded in results/before_fixes/review_checks.txt.

Usage:
    python run_review_checks.py
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time

import pyotp

from attacks.base import ATTACKER_CLINICIAN, ATTACKER_PATIENT, Attack
from mediportal import db as database
from mediportal.app import create_app
from mediportal.config import Layers
from mediportal.layers import data_layer

REPLACE_SQL = (
    "INSERT OR REPLACE INTO prescriptions (id, patient_id, clinician_id, drug, dose, issued_at) "
    "VALUES (1, 1, 3, 'Metformin', '5000 mg twice daily', '2026-11-02T09:15:00')"
)


def report(name: str, weak: bool, detail: str) -> None:
    print(f"[{'WEAK' if weak else 'ok  '}] {name}: {detail}")


def clinician_view(app, prescription_id: int = 1) -> str:
    client = app.test_client()
    Attack.login_owned(client, app, *ATTACKER_CLINICIAN)
    return client.get(f"/prescriptions/{prescription_id}").get_data(as_text=True)


def check_replace() -> None:
    for spec in ("db", "data"):
        app = create_app(layers=Layers.parse(spec))
        conn = sqlite3.connect(app.config["DB_PATH"])
        try:
            with conn:
                conn.execute(REPLACE_SQL)
            accepted = True
        except sqlite3.DatabaseError:
            accepted = False
        finally:
            conn.close()
        html = clinician_view(app)
        shown = "5000 mg" in html and "INTEGRITY FAILURE" not in html
        report(f"1 REPLACE ({spec} layer only)", shown,
               f"change accepted={accepted}, shown as genuine={shown}")


def check_data_columns() -> None:
    payloads = {
        "password hashes": "' UNION SELECT id, password_hash, role, username FROM users --",
        "prescriptions": "' UNION SELECT id, drug, dose, 'x' FROM prescriptions --",
    }
    for what, payload in payloads.items():
        app = create_app(layers=Layers.parse("data"))
        client = app.test_client()
        Attack.login(client, *ATTACKER_PATIENT)
        html = client.get("/patients/search", query_string={"q": payload}).get_data(as_text=True)
        leaked = ("pbkdf2:sha256" in html) if what == "password hashes" else ("Amlodipine" in html)
        report(f"2 DATA only, {what} in another column", leaked,
               f"leaked={leaked} (known limitation, not fixed)")


def check_audit_recompute() -> None:
    app = create_app(layers=Layers.parse("data"))
    key = app.config["AUDIT_KEY"]
    conn = database.connect(app.config["DB_PATH"])
    for i in range(5):
        data_layer.audit(conn, key, 1, "demo", f"entry {i}")
    conn.execute("UPDATE audit_log SET detail = 'edited' WHERE id = 2")
    conn.execute("DELETE FROM audit_log WHERE id = 3")
    conn.commit()
    before = data_layer.verify_audit_chain(conn, key)
    # The insider has write access to the database file but not the key held
    # by the portal, so they recompute the chain under a key of their own.
    insider_key = os.urandom(32)
    prev = data_layer.GENESIS_HASH
    for row in conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall():
        material = json.dumps(
            [prev, row["created_at"], row["user_id"], row["action"], row["detail"]],
            separators=(",", ":"),
        ).encode()
        entry = hmac.new(insider_key, material, hashlib.sha256).hexdigest()
        conn.execute("UPDATE audit_log SET prev_hash = ?, entry_hash = ? WHERE id = ?", (prev, entry, row["id"]))
        prev = entry
    conn.commit()
    after = data_layer.verify_audit_chain(conn, key)
    conn.close()
    report("3 audit chain recomputed by insider", after[0],
           f"after edit {before}, after recomputing all hashes {after}")


def check_throttle_reset() -> None:
    app = create_app(layers=Layers.parse("app"))
    refused = 0
    for rnd in range(10):
        for i in range(4):
            status = app.test_client().post(
                "/login", data={"username": "admin", "password": f"guess{rnd}{i}", "otp": "000000"}
            ).status_code
            refused += status == 429
        Attack.login(app.test_client(), *ATTACKER_PATIENT)   # attacker's own account
    report("4 throttle reset by own login", refused == 0, f"40 guesses, {refused} refused with 429")


def check_totp_replay() -> None:
    app = create_app(layers=Layers.parse("app"))
    code = pyotp.TOTP(app.config["TOTP_SECRETS"]["dr.nguyen"]).now()
    statuses = [
        app.test_client().post(
            "/login", data={"username": ATTACKER_CLINICIAN[0], "password": ATTACKER_CLINICIAN[1], "otp": code}
        ).status_code
        for _ in range(2)
    ]
    report("5 TOTP code reused", statuses == [302, 302], f"same code twice -> {statuses}")


def cost_breakdown(n: int = 300) -> None:
    app = create_app(layers=Layers.parse("data"))
    conn = database.connect(app.config["DB_PATH"])
    cipher, signer, key = app.config["CIPHER"], app.config["SIGNER"], app.config["AUDIT_KEY"]
    rows = conn.execute("SELECT id, diagnosis FROM patients").fetchall()
    rx = conn.execute("SELECT * FROM prescriptions WHERE id = 1").fetchone()

    def per_call(fn) -> float:
        start = time.perf_counter()
        for _ in range(n):
            fn()
        return (time.perf_counter() - start) / n * 1000

    decrypt = per_call(lambda: cipher.decrypt(rows[0]["id"], rows[0]["diagnosis"]))
    verify = per_call(lambda: signer.verify(rx))
    audit = per_call(lambda: data_layer.audit(conn, key, 1, "timing", "x"))
    conn.close()
    print(f"6 data layer cost per call: decrypt one diagnosis {decrypt:.3f} ms, "
          f"verify one signature {verify:.3f} ms, audit INSERT + commit {audit:.3f} ms")


if __name__ == "__main__":
    check_replace()
    check_data_columns()
    check_audit_recompute()
    check_throttle_reset()
    check_totp_replay()
    cost_breakdown()
