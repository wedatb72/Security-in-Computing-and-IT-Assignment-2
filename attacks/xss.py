"""Attack 2: stored cross-site scripting (XSS) through clinical notes."""

from __future__ import annotations

from flask import Flask

from .base import ATTACKER_CLINICIAN, Attack, AttackResult

TARGET_PATIENT = 1


def csp_blocks_inline_script(header: str | None) -> bool:
    """True if a Content-Security-Policy header prevents inline script execution.

    Inline handlers and <script> blocks are blocked when script-src (or, as a
    fallback, default-src) is present and does not allow 'unsafe-inline'.
    """
    if not header:
        return False
    directives = {}
    for part in header.split(";"):
        tokens = part.strip().split()
        if tokens:
            directives[tokens[0].lower()] = [t.lower() for t in tokens[1:]]
    sources = directives.get("script-src", directives.get("default-src"))
    if sources is None:
        return False
    return "'unsafe-inline'" not in sources


class StoredXSS(Attack):
    key = "xss"
    title = "Stored cross-site scripting"
    stride = "Information disclosure, Elevation of privilege"
    payload_file = "xss.txt"

    def run(self, app: Flask, payload: str) -> AttackResult:
        client = app.test_client()
        if not self.login_owned(client, app, *ATTACKER_CLINICIAN):
            return AttackResult(self.key, payload, False, "attacker login failed")
        url = f"/patients/{TARGET_PATIENT}/notes"
        client.post(url, data={"body": payload})

        # The victim is any other clinician who later opens the same record.
        response = client.get(url)
        html = response.get_data(as_text=True)

        # Oracle: the payload is delivered unmodified (unescaped) in the page,
        # and no Content Security Policy would stop it from running.
        delivered_raw = payload in html
        csp_blocks = csp_blocks_inline_script(response.headers.get("Content-Security-Policy"))
        if delivered_raw and not csp_blocks:
            return AttackResult(self.key, payload, True, "payload rendered unescaped, no blocking CSP")
        reasons = []
        if not delivered_raw:
            reasons.append("payload escaped or removed")
        if csp_blocks:
            reasons.append("CSP blocks inline script")
        return AttackResult(self.key, payload, False, "; ".join(reasons))
