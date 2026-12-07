"""Data layer controls (Weeks 2 and 4).

Controls:
    * Field encryption of diagnoses with AES-256-GCM. Every patient has a
      separate key derived with HKDF-SHA256, and the patient id is bound to the
      ciphertext as associated data. The portal releases a key only to users
      allowed to see that patient, independently of the SQL query that
      fetched the row                                           (attack 1)
    * Ed25519 signatures on prescriptions: every clinician holds a signing
      key, and every prescription is verified before it is shown (attack 5)
    * A hash-chained audit log in which every entry commits to the hash of
      the previous entry, so deleting or editing an entry breaks the chain
      (accountability and nonrepudiation). The chain is keyed (HMAC-SHA256):
      an insider who can write the database but does not hold the key cannot
      recompute the later hashes after an edit

In production, the master key, the audit key and the private signing keys
would live in a hardware security module or key management service. In this
prototype they are generated per portal instance and kept in memory.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CIPHERTEXT_PREFIX = "enc:v1:"
RESTRICTED = "[restricted]"
UNDECRYPTABLE = "[undecryptable]"


# --------------------------------------------------------------------------
# Field encryption
# --------------------------------------------------------------------------
class FieldCipher:
    """AES-256-GCM encryption of a patient's diagnosis with a per-patient key."""

    def __init__(self, master_key: bytes | None = None) -> None:
        self._master_key = master_key or AESGCM.generate_key(bit_length=256)

    def _patient_key(self, patient_id: int) -> bytes:
        return HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=f"mediportal/patient/{patient_id}".encode(),
        ).derive(self._master_key)

    @staticmethod
    def _aad(patient_id: int) -> bytes:
        return f"patient:{patient_id}:diagnosis".encode()

    def encrypt(self, patient_id: int, plaintext: str) -> str:
        nonce = os.urandom(12)
        ciphertext = AESGCM(self._patient_key(patient_id)).encrypt(
            nonce, plaintext.encode(), self._aad(patient_id)
        )
        return CIPHERTEXT_PREFIX + base64.b64encode(nonce + ciphertext).decode()

    def decrypt(self, patient_id: int, token: str) -> str:
        """Return the plaintext, or UNDECRYPTABLE if the token is not a valid
        ciphertext for this patient (wrong key, wrong patient or altered)."""
        if not isinstance(token, str) or not token.startswith(CIPHERTEXT_PREFIX):
            return UNDECRYPTABLE
        try:
            raw = base64.b64decode(token[len(CIPHERTEXT_PREFIX):], validate=True)
            plaintext = AESGCM(self._patient_key(patient_id)).decrypt(
                raw[:12], raw[12:], self._aad(patient_id)
            )
        except (ValueError, InvalidTag):
            return UNDECRYPTABLE
        return plaintext.decode()

    def encrypt_all_diagnoses(self, conn: sqlite3.Connection) -> None:
        """Replace every plaintext diagnosis with its ciphertext."""
        rows = conn.execute("SELECT id, diagnosis FROM patients").fetchall()
        for row in rows:
            conn.execute(
                "UPDATE patients SET diagnosis = ? WHERE id = ?",
                (self.encrypt(row["id"], row["diagnosis"]), row["id"]),
            )
        conn.commit()


def may_read_patient(conn: sqlite3.Connection, user: sqlite3.Row, patient_id: object) -> bool:
    """Key release policy: staff may read every patient, a patient only their own.

    The ownership is looked up again with a bound parameter, so this check does
    not depend on the (possibly injected) query that produced the row.
    """
    if user["role"] in ("clinician", "admin"):
        return True
    try:
        pid = int(patient_id)
    except (TypeError, ValueError):
        return False
    row = conn.execute("SELECT owner_user_id FROM patients WHERE id = ?", (pid,)).fetchone()
    return row is not None and row["owner_user_id"] == user["id"]


# --------------------------------------------------------------------------
# Digital signatures on prescriptions
# --------------------------------------------------------------------------
PRESCRIPTION_FIELDS = ("id", "patient_id", "clinician_id", "drug", "dose", "issued_at")


def canonical_prescription(row: sqlite3.Row | dict) -> bytes:
    """Deterministic byte encoding of the signed prescription fields."""
    return json.dumps(
        {field: row[field] for field in PRESCRIPTION_FIELDS},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


@dataclass
class SignatureStatus:
    valid: bool
    message: str


class PrescriptionSigner:
    """Ed25519 key pairs for staff and signing/verification of prescriptions."""

    def __init__(self) -> None:
        self._private: dict[int, Ed25519PrivateKey] = {}
        self.public_keys: dict[int, Ed25519PublicKey] = {}

    def enrol(self, user_id: int) -> None:
        key = Ed25519PrivateKey.generate()
        self._private[user_id] = key
        self.public_keys[user_id] = key.public_key()

    def sign(self, row: sqlite3.Row | dict) -> bytes:
        return self._private[int(row["clinician_id"])].sign(canonical_prescription(row))

    def verify(self, row: sqlite3.Row | dict) -> SignatureStatus:
        public_key = self.public_keys.get(int(row["clinician_id"]))
        signature = row["signature"]
        if public_key is None or not signature:
            return SignatureStatus(False, "INTEGRITY FAILURE: no valid signature on record")
        try:
            public_key.verify(bytes(signature), canonical_prescription(row))
        except InvalidSignature:
            return SignatureStatus(
                False, "INTEGRITY FAILURE: signature invalid, the record has been altered"
            )
        return SignatureStatus(True, "Signature valid (Ed25519)")

    def sign_all(self, conn: sqlite3.Connection) -> None:
        """Enrol all staff and sign the existing prescriptions."""
        for row in conn.execute("SELECT id FROM users WHERE role IN ('clinician', 'admin')"):
            self.enrol(row["id"])
        for row in conn.execute("SELECT * FROM prescriptions").fetchall():
            conn.execute(
                "UPDATE prescriptions SET signature = ? WHERE id = ?", (self.sign(row), row["id"])
            )
        conn.commit()


# --------------------------------------------------------------------------
# Hash-chained audit log
# --------------------------------------------------------------------------
GENESIS_HASH = "0" * 64


def new_audit_key() -> bytes:
    """256-bit key for the audit chain, generated per portal instance."""
    return os.urandom(32)


def _entry_hash(
    key: bytes, prev_hash: str, created_at: str, user_id: int | None, action: str, detail: str
) -> str:
    material = json.dumps(
        [prev_hash, created_at, user_id, action, detail], separators=(",", ":")
    ).encode()
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def audit(
    conn: sqlite3.Connection, key: bytes, user_id: int | None, action: str, detail: str = ""
) -> None:
    """Append one entry that commits to the hash of the previous entry."""
    last = conn.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = last["entry_hash"] if last else GENESIS_HASH
    created_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    conn.execute(
        "INSERT INTO audit_log (created_at, user_id, action, detail, prev_hash, entry_hash) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (created_at, user_id, action, detail, prev_hash,
         _entry_hash(key, prev_hash, created_at, user_id, action, detail)),
    )
    conn.commit()


def verify_audit_chain(conn: sqlite3.Connection, key: bytes) -> tuple[bool, int | None]:
    """Recompute the chain. Returns (True, None) or (False, id of first bad entry)."""
    expected_prev = GENESIS_HASH
    for row in conn.execute("SELECT * FROM audit_log ORDER BY id"):
        recomputed = _entry_hash(
            key, row["prev_hash"], row["created_at"], row["user_id"], row["action"], row["detail"]
        )
        if row["prev_hash"] != expected_prev or row["entry_hash"] != recomputed:
            return False, row["id"]
        expected_prev = row["entry_hash"]
    return True, None
