"""Attack 4: credential stuffing against the login form.

Each payload is one "username:password" pair taken from a (synthetic) list of
credentials leaked by another website. Unlike the other attacks, credential
stuffing is a volume attack: all pairs are replayed against the same portal
instance, so that rate limiting and lockout can take effect.
"""

from __future__ import annotations

from typing import Callable

from flask import Flask

from .base import Attack, AttackResult


class CredentialStuffing(Attack):
    key = "stuffing"
    title = "Credential stuffing"
    stride = "Spoofing, Denial of service"
    payload_file = "stuffing.txt"

    def run(self, app: Flask, payload: str) -> AttackResult:
        username, _, password = payload.partition(":")
        client = app.test_client()
        # Oracle: the leaked pair yields an authenticated session.
        if self.login(client, username, password):
            return AttackResult(self.key, payload, True, f"account '{username}' taken over")
        return AttackResult(self.key, payload, False, "login rejected")

    def run_all(self, app_factory: Callable[[], Flask]) -> list[AttackResult]:
        """Replay the whole list against ONE instance, as a real bot would."""
        app = app_factory()
        return [self.run(app, payload) for payload in self.payloads()]
