"""Tests for the fixes made after the code review (see run_review_checks.py)."""

from __future__ import annotations

import sqlite3

import pytest

from mediportal.app import create_app
from mediportal.config import Layers

REPLACE_SQL = (
    "INSERT OR REPLACE INTO prescriptions (id, patient_id, clinician_id, drug, dose, issued_at) "
    "VALUES (1, 1, 3, 'Metformin', '5000 mg twice daily', '2026-11-02T09:15:00')"
)


# --------------------------------------------------------------- fix 1 (DB)
def test_db_layer_refuses_insert_or_replace():
    app = create_app(layers=Layers.parse("db"))
    conn = sqlite3.connect(app.config["DB_PATH"])
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with conn:
            conn.execute(REPLACE_SQL)
    dose = conn.execute("SELECT dose FROM prescriptions WHERE id = 1").fetchone()[0]
    conn.close()
    assert "5000 mg" not in dose


def test_db_layer_still_accepts_a_new_prescription():
    app = create_app(layers=Layers.parse("db"))
    conn = sqlite3.connect(app.config["DB_PATH"])
    with conn:
        conn.execute(
            "INSERT INTO prescriptions (patient_id, clinician_id, drug, dose, issued_at) "
            "VALUES (1, 3, 'Metformin', '500 mg once daily', '2026-12-07T09:00:00')"
        )
    conn.close()


# -------------------------------------------------------------- fix 2 (APP)
def _post_login(app, username, password, address="10.0.0.1", otp="000000"):
    client = app.test_client()
    return client.post(
        "/login",
        data={"username": username, "password": password, "otp": otp},
        environ_base={"REMOTE_ADDR": address},
    ).status_code


def test_own_successful_login_does_not_reset_address_throttle():
    app = create_app(layers=Layers.parse("app"))
    codes = [_post_login(app, "admin", f"guess{i}") for i in range(4)]
    assert _post_login(app, "an.patient", "Mango#Tree91") == 302   # attacker's own account
    codes += [_post_login(app, "admin", f"guess{i}") for i in range(4, 7)]
    assert codes == [401] * 5 + [429, 429]


def test_account_is_throttled_across_many_addresses():
    app = create_app(layers=Layers.parse("app"))
    codes = [_post_login(app, "admin", f"guess{i}", address=f"10.0.1.{i}") for i in range(12)]
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


def test_account_counter_resets_after_its_own_successful_login():
    app = create_app(layers=Layers.parse("app"))
    for i in range(9):
        _post_login(app, "an.patient", f"typo{i}", address=f"10.0.2.{i}")
    assert _post_login(app, "an.patient", "Mango#Tree91", address="10.0.3.1") == 302
    assert _post_login(app, "an.patient", "typo", address="10.0.3.2") == 401


# -------------------------------------------------------------- fix 3 (APP)
def test_totp_code_is_accepted_only_once():
    import pyotp

    app = create_app(layers=Layers.parse("app"))
    code = pyotp.TOTP(app.config["TOTP_SECRETS"]["dr.nguyen"]).now()
    first = _post_login(app, "dr.nguyen", "Pho-Saigon-2024", otp=code)
    second = _post_login(app, "dr.nguyen", "Pho-Saigon-2024", otp=code, address="10.0.4.1")
    assert (first, second) == (302, 401)


def test_older_totp_code_is_refused_after_a_newer_one():
    import time

    import pyotp

    app = create_app(layers=Layers.parse("app"))
    totp = pyotp.TOTP(app.config["TOTP_SECRETS"]["dr.nguyen"])
    step = totp.timecode(time.time())
    assert _post_login(app, "dr.nguyen", "Pho-Saigon-2024", otp=totp.generate_otp(step)) == 302
    old = totp.generate_otp(step - 1)   # still inside the drift window, but older
    assert _post_login(app, "dr.nguyen", "Pho-Saigon-2024", otp=old, address="10.0.4.2") == 401


# ------------------------------------------------------------- fix 4 (DATA)
def test_insider_cannot_recompute_the_keyed_audit_chain():
    import hashlib
    import hmac
    import json
    import os

    from mediportal import db as database
    from mediportal.layers import data_layer

    app = create_app(layers=Layers.parse("data"))
    key = app.config["AUDIT_KEY"]
    conn = database.connect(app.config["DB_PATH"])
    for i in range(5):
        data_layer.audit(conn, key, 1, "demo", f"entry {i}")
    conn.execute("UPDATE audit_log SET detail = 'edited' WHERE id = 2")
    conn.commit()
    assert data_layer.verify_audit_chain(conn, key) == (False, 2)

    # The insider recomputes every hash, once as plain SHA-256 (the old scheme)
    # and once as HMAC under a key of their own. Neither passes verification.
    def recompute(entry_hash):
        prev = data_layer.GENESIS_HASH
        for row in conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall():
            material = json.dumps(
                [prev, row["created_at"], row["user_id"], row["action"], row["detail"]],
                separators=(",", ":"),
            ).encode()
            entry = entry_hash(material)
            conn.execute(
                "UPDATE audit_log SET prev_hash = ?, entry_hash = ? WHERE id = ?",
                (prev, entry, row["id"]),
            )
            prev = entry
        conn.commit()

    recompute(lambda m: hashlib.sha256(m).hexdigest())
    assert data_layer.verify_audit_chain(conn, key) == (False, 1)
    guessed = os.urandom(32)
    recompute(lambda m: hmac.new(guessed, m, hashlib.sha256).hexdigest())
    assert data_layer.verify_audit_chain(conn, key) == (False, 1)
    conn.close()
