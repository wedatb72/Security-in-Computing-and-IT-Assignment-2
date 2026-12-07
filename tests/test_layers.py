"""Step 2: the security layers block the attacks, alone and together, while the
portal stays usable for legitimate users."""

from __future__ import annotations

import sqlite3

import pyotp
import pytest

from attacks import ALL_ATTACKS
from attacks.base import ATTACKER_CLINICIAN, ATTACKER_PATIENT, Attack
from mediportal.app import create_app
from mediportal.config import Layers
from mediportal.layers import app_layer, data_layer

ALL = Layers.parse("all")
ATTACK = {a.key: a for a in ALL_ATTACKS}


def successes(attack_key: str, layers: Layers) -> int:
    results = ATTACK[attack_key].run_all(lambda: create_app(layers=layers))
    return sum(r.success for r in results)


# ----------------------------------------------------------- configuration
def test_layer_parsing():
    assert Layers.parse("none") == Layers()
    assert Layers.parse("app, db") == Layers(app=True, db=True)
    assert Layers.parse("all").label() == "app+os+db+data"
    assert len(Layers.all_combinations()) == 16
    with pytest.raises(ValueError):
        Layers.parse("firewall")


# ------------------------------------------- every attack fails with all on
@pytest.mark.parametrize("attack", ALL_ATTACKS, ids=lambda a: a.key)
def test_all_layers_block_every_payload(attack):
    assert successes(attack.key, ALL) == 0


# --------------------------------------- each layer on its own (redundancy)
@pytest.mark.parametrize(
    "attack_key, layer",
    [
        ("sqli", "app"), ("sqli", "db"), ("sqli", "data"),
        ("xss", "app"), ("xss", "db"),
        ("cmdi", "app"), ("cmdi", "os"),
        ("stuffing", "app"),
        ("tampering", "db"), ("tampering", "data"),
    ],
)
def test_single_layer_blocks_attack(attack_key, layer):
    assert successes(attack_key, Layers.parse(layer)) == 0


@pytest.mark.parametrize(
    "attack_key, layer",
    [("xss", "os"), ("xss", "data"), ("stuffing", "db"), ("tampering", "app"), ("cmdi", "db")],
)
def test_unrelated_layer_does_not_block_attack(attack_key, layer):
    """Documents the limits of each layer: these pairs are not protected."""
    assert successes(attack_key, Layers.parse(layer)) > 0


# ------------------------------------------------------ legitimate use
def staff_client(app, username="dr.nguyen", password="Pho-Saigon-2024"):
    client = app.test_client()
    assert Attack.login_owned(client, app, username, password)
    return client


def test_staff_login_requires_totp_code():
    app = create_app(layers=ALL)
    client = app.test_client()
    assert not Attack.login(client, *ATTACKER_CLINICIAN)   # password only
    secret = app.config["TOTP_SECRETS"]["dr.nguyen"]
    response = client.post(
        "/login",
        data={"username": "dr.nguyen", "password": "Pho-Saigon-2024", "otp": pyotp.TOTP(secret).now()},
    )
    assert response.status_code == 302


def test_patient_search_still_works_and_decrypts_own_record():
    client = create_app(layers=ALL).test_client()
    assert Attack.login(client, *ATTACKER_PATIENT)
    html = client.get("/patients/search", query_string={"q": "Nguyen Van"}).get_data(as_text=True)
    assert "Type 2 diabetes [CANARY-P1]" in html
    assert "CANARY-P2" not in html


def test_diagnoses_are_encrypted_at_rest():
    app = create_app(layers=ALL)
    conn = sqlite3.connect(app.config["DB_PATH"])
    stored = [row[0] for row in conn.execute("SELECT diagnosis FROM patients")]
    conn.close()
    assert all(value.startswith(data_layer.CIPHERTEXT_PREFIX) for value in stored)
    assert not any("CANARY" in value for value in stored)


def test_plain_text_note_is_accepted_and_escaped():
    app = create_app(layers=ALL)
    client = staff_client(app)
    client.post("/patients/1/notes", data={"body": "BP 120/80, patient stable & alert"})
    html = client.get("/patients/1/notes").get_data(as_text=True)
    assert "BP 120/80, patient stable &amp; alert" in html


def test_security_headers_present():
    app = create_app(layers=ALL)
    response = staff_client(app).get("/dashboard")
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"


def test_registered_device_can_still_be_pinged():
    app = create_app(layers=ALL)
    html = staff_client(app).post("/devices/ping", data={"host": "127.0.0.1"}).get_data(as_text=True)
    assert "Rejected: only registered" not in html


def test_genuine_prescription_shows_valid_signature():
    app = create_app(layers=ALL)
    html = staff_client(app).get("/prescriptions/1").get_data(as_text=True)
    assert "Signature valid (Ed25519)" in html
    assert "Metformin" in html


def test_throttle_blocks_after_five_failures():
    client = create_app(layers=ALL).test_client()
    codes = [
        client.post("/login", data={"username": "an.patient", "password": f"guess{i}"}).status_code
        for i in range(7)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5:] == [429, 429]


def test_audit_chain_detects_edited_entry():
    app = create_app(layers=ALL)
    staff_client(app).get("/prescriptions/1")
    conn = sqlite3.connect(app.config["DB_PATH"])
    conn.row_factory = sqlite3.Row
    assert data_layer.verify_audit_chain(conn, app.config["AUDIT_KEY"]) == (True, None)
    conn.execute("UPDATE audit_log SET detail = 'nothing to see' WHERE id = 1")
    conn.commit()
    assert data_layer.verify_audit_chain(conn, app.config["AUDIT_KEY"]) == (False, 1)
    conn.close()


def test_admin_sees_verified_audit_log():
    app = create_app(layers=ALL)
    html = staff_client(app, "admin", "Admin@MediPortal1").get("/admin/audit").get_data(as_text=True)
    assert "Hash chain verified" in html


@pytest.mark.parametrize(
    "term, ok",
    [("Nguyen", True), ("Trần Thị Bình", True), ("", True), ("O'Brien", False), ("' OR 1=1 --", False), ("a%", False)],
)
def test_search_term_allow_list(term, ok):
    assert app_layer.is_valid_search_term(term) is ok
