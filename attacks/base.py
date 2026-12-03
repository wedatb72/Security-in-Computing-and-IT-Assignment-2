"""Common interface for the five attack scripts.

Every attack replays a fixed payload set against a fresh portal instance and
decides, for each payload, whether the attack succeeded. The success test (the
"oracle") is objective and automatic, so that the evaluation harness can run
all payloads against all layer configurations without human judgement.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pyotp
from flask import Flask
from flask.testing import FlaskClient

PAYLOAD_DIR = Path(__file__).parent / "payloads"

# Credentials of the synthetic accounts the attacker is assumed to control
# (or, for attack 5, the insider's own legitimate account).
ATTACKER_PATIENT = ("an.patient", "Mango#Tree91")
ATTACKER_CLINICIAN = ("dr.nguyen", "Pho-Saigon-2024")


@dataclass(frozen=True)
class AttackResult:
    """Outcome of one payload against one portal instance."""

    attack: str
    payload: str
    success: bool
    evidence: str


class Attack(ABC):
    """Base class: subclasses define metadata, payload parsing and the oracle."""

    key: str            # short identifier, e.g. "sqli"
    title: str          # human-readable name
    stride: str         # STRIDE categories this attack maps to
    payload_file: str   # file name inside attacks/payloads/

    def payloads(self) -> list[str]:
        """Load payloads: one per line; blank lines and '#' comments are skipped.

        The escape sequence \\n inside a payload is turned into a real newline,
        which some command injection payloads need.
        """
        lines = (PAYLOAD_DIR / self.payload_file).read_text(encoding="utf-8").splitlines()
        return [
            line.replace("\\n", "\n")
            for line in lines
            if line.strip() and not line.lstrip().startswith("#")
        ]

    @staticmethod
    def login(client: FlaskClient, username: str, password: str) -> bool:
        """Sign in through the normal login form; True if the portal accepted it."""
        response = client.post("/login", data={"username": username, "password": password})
        return response.status_code == 302 and response.headers.get("Location", "").endswith(
            "/dashboard"
        )

    @classmethod
    def login_owned(cls, client: FlaskClient, app: Flask, username: str, password: str) -> bool:
        """Sign in to an account the attacker fully controls.

        Attacks 2, 3 and 5 are carried out by a malicious or compromised insider
        who has a legitimate staff account. If the application layer enforces
        multi-factor authentication, this insider also holds the second factor,
        so the current TOTP code is supplied.
        """
        secret = app.config.get("TOTP_SECRETS", {}).get(username)
        if secret is None:
            return cls.login(client, username, password)
        response = client.post(
            "/login",
            data={"username": username, "password": password, "otp": pyotp.TOTP(secret).now()},
        )
        return response.status_code == 302

    @abstractmethod
    def run(self, app: Flask, payload: str) -> AttackResult:
        """Execute one payload against the given app and apply the oracle."""

    def run_all(self, app_factory: Callable[[], Flask]) -> list[AttackResult]:
        """Run every payload against its own fresh portal instance."""
        return [self.run(app_factory(), payload) for payload in self.payloads()]
