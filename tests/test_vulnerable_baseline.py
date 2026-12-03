"""Step 1 baseline: with every security layer off, all five attacks succeed,
while legitimate use of the portal still works."""

from __future__ import annotations

import pytest

from attacks import ALL_ATTACKS
from attacks.base import ATTACKER_PATIENT, Attack
from mediportal.app import create_app


@pytest.mark.parametrize("attack", ALL_ATTACKS, ids=lambda a: a.key)
def test_each_payload_set_has_twenty_payloads(attack):
    assert len(attack.payloads()) == 20


@pytest.mark.parametrize("attack", ALL_ATTACKS, ids=lambda a: a.key)
def test_attack_succeeds_against_vulnerable_portal(attack):
    results = attack.run_all(create_app)
    assert any(r.success for r in results), f"{attack.title}: no payload succeeded"


def test_credential_stuffing_hits_exactly_the_reused_passwords():
    attack = next(a for a in ALL_ATTACKS if a.key == "stuffing")
    hits = {r.payload for r in attack.run_all(create_app) if r.success}
    assert hits == {"dr.tran:Summer2023!", "nurse.le:letmein123"}


def test_benign_search_returns_only_own_record():
    client = create_app().test_client()
    assert Attack.login(client, *ATTACKER_PATIENT)
    html = client.get("/patients/search", query_string={"q": "Nguyen"}).get_data(as_text=True)
    assert "CANARY-P1" in html
    assert "CANARY-P2" not in html


def test_patient_cannot_open_notes():
    client = create_app().test_client()
    assert Attack.login(client, *ATTACKER_PATIENT)
    assert client.get("/patients/1/notes").status_code == 403


def test_wrong_password_is_rejected():
    client = create_app().test_client()
    assert not Attack.login(client, "dr.nguyen", "wrong")
