"""Application layer controls (Weeks 7 and 8).

Controls:
    * allow-list validation of the patient search term          (attack 1)
    * Content Security Policy and other security headers         (attack 2)
    * allow-list of registered device hosts                      (attack 3)
    * login throttling per client address                        (attack 4)
    * time-based one-time passwords (TOTP) for staff accounts    (attack 4)

Output encoding for attack 2 is applied in the notes template, which escapes
note bodies whenever this layer is active.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from collections import defaultdict, deque

import pyotp
from flask import Response

# Names consist of letters (including Vietnamese diacritics), spaces, dots and
# hyphens. Quotes, percent signs, digits and SQL comment markers are rejected.
SEARCH_TERM = re.compile(r"[^\W\d_]+(?:[ .\-][^\W\d_]+)*")
MAX_SEARCH_LENGTH = 60

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)

STAFF_ROLES = ("clinician", "admin")


def is_valid_search_term(term: str) -> bool:
    """Allow-list check: an empty term or a plain personal name."""
    if term == "":
        return True
    return len(term) <= MAX_SEARCH_LENGTH and SEARCH_TERM.fullmatch(term) is not None


def apply_security_headers(response: Response) -> Response:
    """Add browser-side protections to every response."""
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def is_registered_device(conn: sqlite3.Connection, host: str) -> bool:
    """Only hosts of devices registered by an administrator may be pinged."""
    row = conn.execute("SELECT 1 FROM devices WHERE host = ?", (host,)).fetchone()
    return row is not None


class LoginThrottle:
    """Sliding-window limit on failed logins per client address.

    After MAX_FAILURES failed attempts within WINDOW_SECONDS, every further
    attempt from that address is refused until the window has passed. This
    follows the NIST SP 800-63B-4 requirement to limit failed authentication
    attempts.
    """

    MAX_FAILURES = 5
    WINDOW_SECONDS = 15 * 60

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._failures[key]
        while attempts and now - attempts[0] > self.WINDOW_SECONDS:
            attempts.popleft()
        return attempts

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.MAX_FAILURES

    def record_failure(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


def enrol_staff_mfa(conn: sqlite3.Connection) -> dict[str, str]:
    """Give every staff account a TOTP secret and return {username: secret}.

    In production each user would scan the secret as a QR code into an
    authenticator app. Here the secrets are returned so that the legitimate
    users in the tests and the demo can produce valid codes.
    """
    secrets_by_user: dict[str, str] = {}
    rows = conn.execute(
        "SELECT id, username FROM users WHERE role IN (?, ?)", STAFF_ROLES
    ).fetchall()
    for row in rows:
        secret = pyotp.random_base32()
        conn.execute("UPDATE users SET totp_secret = ? WHERE id = ?", (secret, row["id"]))
        secrets_by_user[row["username"]] = secret
    conn.commit()
    return secrets_by_user


def verify_totp(secret: str | None, code: str) -> bool:
    """Check a six-digit TOTP code, allowing one 30-second step of clock drift."""
    if not secret or not re.fullmatch(r"\d{6}", code or ""):
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)
