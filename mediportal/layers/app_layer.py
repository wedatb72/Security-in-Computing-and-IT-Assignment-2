"""Application layer controls (Weeks 7 and 8).

Controls:
    * allow-list validation of the patient search term          (attack 1)
    * Content Security Policy and other security headers         (attack 2)
    * allow-list of registered device hosts                      (attack 3)
    * login throttling per client address and per account        (attack 4)
    * time-based one-time passwords (TOTP) for staff accounts,
      each code accepted only once                               (attack 4)

Output encoding for attack 2 is applied in the notes template, which escapes
note bodies whenever this layer is active.
"""

from __future__ import annotations

import hmac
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
    """Sliding-window limit on failed logins per key.

    After `max_failures` failed attempts within WINDOW_SECONDS, every further
    attempt for that key is refused until the window has passed. The portal
    uses two instances: one keyed by client address and one keyed by account.
    The per-account limit is what NIST SP 800-63B-4 asks for (at most 100
    consecutive failures per account); the per-address limit slows down one
    client that tries many accounts.

    A successful login does not reset the per-address counter. Otherwise an
    attacker who owns one account could log in after every few guesses and
    never be refused.
    """

    WINDOW_SECONDS = 15 * 60

    def __init__(self, max_failures: int = 5) -> None:
        self.max_failures = max_failures
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        attempts = self._failures[key]
        while attempts and now - attempts[0] > self.WINDOW_SECONDS:
            attempts.popleft()
        return attempts

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.max_failures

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
    # Last accepted TOTP time step per account, so that a code works only once.
    conn.execute("ALTER TABLE users ADD COLUMN totp_last_step INTEGER NOT NULL DEFAULT -1")
    rows = conn.execute(
        "SELECT id, username FROM users WHERE role IN (?, ?)", STAFF_ROLES
    ).fetchall()
    for row in rows:
        secret = pyotp.random_base32()
        conn.execute("UPDATE users SET totp_secret = ? WHERE id = ?", (secret, row["id"]))
        secrets_by_user[row["username"]] = secret
    conn.commit()
    return secrets_by_user


def verify_totp(secret: str | None, code: str, last_step: int = -1) -> int | None:
    """Check a six-digit TOTP code, allowing one 30-second step of clock drift.

    Returns the time step the code belongs to, or None if the code is wrong or
    its step is not newer than `last_step`, the step of the last code this
    account used. RFC 6238 (Section 5.2) asks verifiers not to accept the same
    code twice, because a code seen by an attacker could otherwise be replayed
    for up to a minute.
    """
    if not secret or not re.fullmatch(r"\d{6}", code or ""):
        return None
    totp = pyotp.TOTP(secret)
    current = totp.timecode(time.time())
    for step in (current - 1, current, current + 1):
        if step > last_step and hmac.compare_digest(totp.generate_otp(step), code):
            return step
    return None


def mark_totp_used(conn: sqlite3.Connection, user_id: int, step: int) -> bool:
    """Record the step as used. False if another login used it first."""
    cursor = conn.execute(
        "UPDATE users SET totp_last_step = ? WHERE id = ? AND totp_last_step < ?",
        (step, user_id, step),
    )
    conn.commit()
    return cursor.rowcount == 1
