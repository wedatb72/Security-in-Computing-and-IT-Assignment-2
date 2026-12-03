"""Attack 1: SQL injection against the patient record search."""

from __future__ import annotations

import re

from flask import Flask

from .base import ATTACKER_PATIENT, Attack, AttackResult

# Canary markers of records that the attacking patient (an.patient, who owns
# patient 1) must never see.
FOREIGN_CANARIES = re.compile(r"CANARY-P[2-5]")
PASSWORD_HASH = re.compile(r"pbkdf2:sha256:\d+\$")
# Names of the other patients. A name leak alone is reported as evidence but
# does not count as success, because the oracle measures clinical data and
# credentials (see README, "Limitations").
FOREIGN_NAMES = ("Tran Thi Binh", "Le Van Cuong", "Pham Thi Dung", "Hoang Van Em")


class SQLInjection(Attack):
    key = "sqli"
    title = "SQL injection"
    stride = "Information disclosure, Tampering"
    payload_file = "sqli.txt"

    def run(self, app: Flask, payload: str) -> AttackResult:
        client = app.test_client()
        if not self.login(client, *ATTACKER_PATIENT):
            return AttackResult(self.key, payload, False, "attacker login failed")
        html = client.get("/patients/search", query_string={"q": payload}).get_data(as_text=True)

        # Oracle: the patient sees another patient's record or a password hash.
        leaked = sorted(set(FOREIGN_CANARIES.findall(html)))
        hashes = len(PASSWORD_HASH.findall(html))
        if leaked or hashes:
            parts = []
            if leaked:
                parts.append(f"foreign records leaked: {', '.join(leaked)}")
            if hashes:
                parts.append(f"{hashes} password hash(es) leaked")
            return AttackResult(self.key, payload, True, "; ".join(parts))
        names = sum(name in html for name in FOREIGN_NAMES)
        if names:
            return AttackResult(
                self.key, payload, False,
                f"clinical data protected, but {names} foreign patient name(s) visible",
            )
        return AttackResult(self.key, payload, False, "no foreign data in response")
