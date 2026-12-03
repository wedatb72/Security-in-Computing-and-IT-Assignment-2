"""Attack 3: OS command injection through the medical device health check."""

from __future__ import annotations

from flask import Flask

from .base import ATTACKER_CLINICIAN, Attack, AttackResult

# Every payload tries to create this file in the portal's working directory.
# Its existence after the request proves that an injected command ran.
CANARY_FILE = "pwned.txt"


class CommandInjection(Attack):
    key = "cmdi"
    title = "OS command injection"
    stride = "Elevation of privilege, Tampering, Denial of service"
    payload_file = "cmdi.txt"

    def run(self, app: Flask, payload: str) -> AttackResult:
        canary = app.config["WORK_DIR"] / CANARY_FILE
        canary.unlink(missing_ok=True)
        client = app.test_client()
        if not self.login_owned(client, app, *ATTACKER_CLINICIAN):
            return AttackResult(self.key, payload, False, "attacker login failed")
        client.post("/devices/ping", data={"host": payload})

        # Oracle: the canary file exists, so an attacker-chosen command ran.
        if canary.exists():
            return AttackResult(self.key, payload, True, f"injected command created {CANARY_FILE}")
        return AttackResult(self.key, payload, False, "no injected command executed")
