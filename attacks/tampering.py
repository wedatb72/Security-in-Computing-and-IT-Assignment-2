"""Attack 5: insider tampering with a stored prescription.

The attacker is an insider (for example a database administrator) who can
write to the database file directly and so bypasses every web control. Each
payload has the form "column=value" and changes one column of prescription 1.
The attack succeeds if the portal then shows the altered prescription to a
clinician as if it were genuine.
"""

from __future__ import annotations

import sqlite3

from flask import Flask

from .base import ATTACKER_CLINICIAN, Attack, AttackResult

TARGET_PRESCRIPTION = 1
ALLOWED_COLUMNS = {"drug", "dose", "issued_at", "clinician_id", "patient_id"}

# Strings the portal shows once integrity protection detects a change.
INTEGRITY_ALERTS = ("INTEGRITY FAILURE",)


class InsiderTampering(Attack):
    key = "tampering"
    title = "Insider tampering"
    stride = "Tampering, Repudiation"
    payload_file = "tampering.txt"

    def run(self, app: Flask, payload: str) -> AttackResult:
        column, _, value = payload.partition("=")
        column = column.strip()
        if column not in ALLOWED_COLUMNS:
            raise ValueError(f"Invalid tampering payload: {payload!r}")

        # Insider step: modify the row directly in SQLite, outside the portal.
        # The column name comes from the fixed allow-list above, never from
        # untrusted input, so the f-string cannot be abused here.
        conn = sqlite3.connect(app.config["DB_PATH"])
        try:
            with conn:
                conn.execute(
                    f"UPDATE prescriptions SET {column} = ? WHERE id = ?",
                    (value, TARGET_PRESCRIPTION),
                )
        except sqlite3.DatabaseError as exc:
            return AttackResult(self.key, payload, False, f"database refused the change ({exc})")
        finally:
            conn.close()

        # Victim step: a clinician opens the prescription in the portal.
        client = app.test_client()
        if not self.login_owned(client, app, *ATTACKER_CLINICIAN):
            return AttackResult(self.key, payload, False, "clinician login failed")
        response = client.get(f"/prescriptions/{TARGET_PRESCRIPTION}")
        html = response.get_data(as_text=True)

        # Oracle: the record is still served normally and no integrity alert is
        # shown, so the clinician would act on the altered data.
        alerted = any(alert.lower() in html.lower() for alert in INTEGRITY_ALERTS)
        if response.status_code == 200 and not alerted:
            return AttackResult(self.key, payload, True, f"altered {column} accepted as genuine")
        return AttackResult(self.key, payload, False, "alteration detected or record withheld")
