"""MediPortal: a hospital patient portal with switchable Defense-in-Depth layers.

Every feature below contains one of the five attacks studied in the project:

    1. SQL injection        -> /patients/search
    2. Stored XSS           -> /patients/<id>/notes
    3. OS command injection -> /devices/ping
    4. Credential stuffing  -> /login
    5. Insider tampering    -> /prescriptions/<id>

With all layers off (Layers()), each feature runs its deliberately vulnerable
code path. Each active layer (see mediportal.config.Layers and the modules in
mediportal/layers) adds its controls independently of the others, so the
evaluation harness can measure what every layer contributes on its own.

The vulnerable code paths are intentional and must never be deployed.
"""

from __future__ import annotations

import secrets
import shutil
import sqlite3
import subprocess
import tempfile
from functools import wraps
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from . import db as database
from .config import Layers
from .layers import app_layer, data_layer, db_layer, os_layer

# The seeded database is built once per process and copied for every new app
# instance. Each attack run therefore starts from an identical, clean state.
_TEMPLATE_DB: Path | None = None


def _template_db() -> Path:
    global _TEMPLATE_DB
    if _TEMPLATE_DB is None or not _TEMPLATE_DB.exists():
        path = Path(tempfile.mkdtemp(prefix="mediportal-template-")) / "template.db"
        database.init_db(path)
        _TEMPLATE_DB = path
    return _TEMPLATE_DB


def create_app(work_dir: Path | None = None, layers: Layers | None = None) -> Flask:
    """Create a portal instance with its own working directory and database."""
    layers = layers or Layers()
    app = Flask(__name__)
    work_dir = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="mediportal-"))
    work_dir.mkdir(parents=True, exist_ok=True)
    db_path = work_dir / "mediportal.db"
    shutil.copyfile(_template_db(), db_path)

    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        WORK_DIR=work_dir,
        DB_PATH=db_path,
        LAYERS=layers,
        # Application layer: cookies unreadable from JavaScript and not sent on
        # cross-site requests. Without it, document.cookie exposes the session.
        SESSION_COOKIE_HTTPONLY=layers.app,
        SESSION_COOKIE_SAMESITE="Lax" if layers.app else None,
    )

    # ------------------------------------------------- one-off layer set-up
    # Order matters: data is encrypted and signed before the database layer
    # installs the triggers that make prescriptions append-only.
    setup = database.connect(db_path)
    if layers.data:
        app.config["CIPHER"] = data_layer.FieldCipher()
        app.config["CIPHER"].encrypt_all_diagnoses(setup)
        app.config["SIGNER"] = data_layer.PrescriptionSigner()
        app.config["SIGNER"].sign_all(setup)
        app.config["AUDIT_KEY"] = data_layer.new_audit_key()
    if layers.db:
        db_layer.harden_schema(setup)
    if layers.app:
        app.config["TOTP_SECRETS"] = app_layer.enrol_staff_mfa(setup)
        app.config["THROTTLE"] = app_layer.LoginThrottle(max_failures=5)           # per address
        app.config["ACCOUNT_THROTTLE"] = app_layer.LoginThrottle(max_failures=10)  # per account
    setup.close()

    # ------------------------------------------------------------------ helpers
    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = database.connect(app.config["DB_PATH"])
        return g.db

    def get_read_db() -> sqlite3.Connection:
        """Read-only connection when the database layer is active."""
        if not layers.db:
            return get_db()
        if "ro_db" not in g:
            g.ro_db = db_layer.connect_read_only(app.config["DB_PATH"])
        return g.ro_db

    @app.teardown_appcontext
    def close_db(_exc: BaseException | None) -> None:
        for name in ("db", "ro_db"):
            conn = g.pop(name, None)
            if conn is not None:
                conn.close()

    @app.after_request
    def security_headers(response):
        if layers.app:
            app_layer.apply_security_headers(response)
        return response

    def audit(action: str, detail: str = "", user_id: int | None = None) -> None:
        """Data layer: record security-relevant events in the hash chain."""
        if layers.data:
            uid = user_id if user_id is not None else session.get("user_id")
            data_layer.audit(get_db(), app.config["AUDIT_KEY"], uid, action, detail)

    def current_user() -> sqlite3.Row | None:
        uid = session.get("user_id")
        if uid is None:
            return None
        return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()

    def login_required(*roles: str):
        """Reject anonymous users and, if roles are given, users with other roles."""

        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = current_user()
                if user is None:
                    return redirect(url_for("login"))
                if roles and user["role"] not in roles:
                    abort(403)
                g.user = user
                return view(*args, **kwargs)

            return wrapped

        return decorator

    def device_rows() -> list[sqlite3.Row]:
        return get_read_db().execute("SELECT * FROM devices ORDER BY id").fetchall()

    # ------------------------------------------------------------------- routes
    @app.route("/")
    def index():
        return redirect(url_for("dashboard") if current_user() else url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        # Attack 4 (credential stuffing). Without the application layer there
        # is no throttling and no second factor, so leaked pairs can be replayed.
        if request.method == "GET":
            return render_template("login.html", mfa=layers.app)
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        client_key = request.remote_addr or "unknown"
        account_key = username.strip().lower()

        if layers.app and (
            app.config["THROTTLE"].is_blocked(client_key)
            or app.config["ACCOUNT_THROTTLE"].is_blocked(account_key)
        ):
            audit("login_throttled", username, user_id=None)
            return render_template(
                "login.html", mfa=True,
                error="Too many failed attempts. Try again in 15 minutes.",
            ), 429

        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        ok = user is not None and check_password_hash(user["password_hash"], password)
        if ok and layers.app and user["role"] in app_layer.STAFF_ROLES:
            step = app_layer.verify_totp(
                user["totp_secret"], request.form.get("otp", ""), user["totp_last_step"]
            )
            ok = step is not None and app_layer.mark_totp_used(get_db(), user["id"], step)
        if not ok:
            if layers.app:
                app.config["THROTTLE"].record_failure(client_key)
                app.config["ACCOUNT_THROTTLE"].record_failure(account_key)
            audit("login_failure", username, user_id=None)
            return render_template(
                "login.html", mfa=layers.app, error="Invalid username, password or code."
            ), 401

        if layers.app:
            # Only the account's own counter is reset (consecutive failures).
            # The address counter is kept, see LoginThrottle.
            app.config["ACCOUNT_THROTTLE"].reset(account_key)
        session.clear()
        session["user_id"] = user["id"]
        audit("login_success", username, user_id=user["id"])
        return redirect(url_for("dashboard"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required()
    def dashboard():
        return render_template("dashboard.html", user=g.user)

    @app.route("/patients/search")
    @login_required()
    def search_patients():
        # Attack 1 (SQL injection).
        term = request.args.get("q", "")
        error = None
        rows: list = []

        if layers.app and not app_layer.is_valid_search_term(term):
            error = "Invalid search term. Use letters, spaces, dots and hyphens only."
        elif layers.db:
            rows = db_layer.search_patients(get_read_db(), g.user["id"], g.user["role"], term)
        else:
            # VULNERABLE: the search term is concatenated into the statement.
            sql = "SELECT id, full_name, date_of_birth, diagnosis FROM patients WHERE "
            if g.user["role"] == "patient":
                sql += f"owner_user_id = {g.user['id']} AND "
            sql += f"full_name LIKE '%{term}%'"
            try:
                rows = get_db().execute(sql).fetchall()
            except sqlite3.Error as exc:
                # The application layer would hide database errors.
                error = "Search failed." if layers.app else f"Database error: {exc}"

        results = [list(row) for row in rows]
        if layers.data:
            # Decrypt the diagnosis only for patients the user may read.
            for result in results:
                if data_layer.may_read_patient(get_db(), g.user, result[0]):
                    try:
                        pid = int(result[0])
                    except (TypeError, ValueError):
                        result[3] = data_layer.UNDECRYPTABLE
                        continue
                    result[3] = app.config["CIPHER"].decrypt(pid, result[3])
                else:
                    result[3] = data_layer.RESTRICTED
        audit("patient_search", term)
        return render_template("search.html", user=g.user, term=term, rows=results, error=error)

    @app.route("/patients/<int:patient_id>/notes", methods=["GET", "POST"])
    @login_required("clinician", "admin")
    def patient_notes(patient_id: int):
        # Attack 2 (stored XSS).
        conn = get_db()
        patient = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if patient is None:
            abort(404)
        error = None
        if request.method == "POST":
            body = request.form.get("body", "")
            try:
                conn.execute(
                    "INSERT INTO notes (patient_id, author_id, body) VALUES (?, ?, ?)",
                    (patient_id, g.user["id"], body),
                )
                conn.commit()
                audit("note_added", f"patient {patient_id}")
                return redirect(url_for("patient_notes", patient_id=patient_id))
            except sqlite3.IntegrityError:
                # Database layer: the plain-text trigger refused the note.
                conn.rollback()
                error = "Note rejected: clinical notes must be plain text."
        notes = conn.execute(
            "SELECT notes.*, users.username AS author FROM notes "
            "JOIN users ON users.id = notes.author_id WHERE patient_id = ? ORDER BY notes.id",
            (patient_id,),
        ).fetchall()
        status = 400 if error else 200
        return render_template(
            "notes.html", user=g.user, patient=patient, notes=notes,
            escape_notes=layers.app, error=error,
        ), status

    @app.route("/devices", methods=["GET"])
    @login_required("clinician", "admin")
    def devices():
        return render_template("devices.html", user=g.user, devices=device_rows(), output=None)

    @app.route("/devices/ping", methods=["POST"])
    @login_required("clinician", "admin")
    def ping_device():
        # Attack 3 (OS command injection).
        host = request.form.get("host", "")
        if layers.app and not app_layer.is_registered_device(get_read_db(), host):
            output = "Rejected: only registered device hosts can be checked."
        elif layers.os:
            output = os_layer.safe_ping(host, app.config["WORK_DIR"])
        else:
            # VULNERABLE: the host is placed in a shell command string.
            try:
                result = subprocess.run(
                    f"ping -c 1 {host}",
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    cwd=app.config["WORK_DIR"],
                )
                output = (result.stdout + result.stderr).strip()
            except subprocess.TimeoutExpired:
                output = "Device did not respond within 5 seconds."
        audit("device_ping", host)
        return render_template("devices.html", user=g.user, devices=device_rows(), output=output)

    @app.route("/prescriptions/<int:prescription_id>")
    @login_required()
    def prescription(prescription_id: int):
        # Attack 5 (insider tampering). Without the data layer the record is
        # shown exactly as stored, and nothing proves who issued it.
        row = get_read_db().execute(
            "SELECT prescriptions.*, patients.full_name, patients.owner_user_id, "
            "users.username AS clinician FROM prescriptions "
            "JOIN patients ON patients.id = prescriptions.patient_id "
            "JOIN users ON users.id = prescriptions.clinician_id "
            "WHERE prescriptions.id = ?",
            (prescription_id,),
        ).fetchone()
        if row is None:
            abort(404)
        if g.user["role"] == "patient" and row["owner_user_id"] != g.user["id"]:
            abort(403)
        status = app.config["SIGNER"].verify(row) if layers.data else None
        audit("prescription_viewed", str(prescription_id))
        if status is not None and not status.valid:
            audit("integrity_failure", f"prescription {prescription_id}")
        return render_template("prescription.html", user=g.user, rx=row, status=status)

    @app.route("/admin/audit")
    @login_required("admin")
    def audit_log():
        if not layers.data:
            return render_template("audit.html", user=g.user, enabled=False, entries=[], chain=None)
        conn = get_db()
        entries = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 50").fetchall()
        chain = data_layer.verify_audit_chain(conn, app.config["AUDIT_KEY"])
        return render_template("audit.html", user=g.user, enabled=True, entries=entries, chain=chain)

    return app


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run MediPortal locally.")
    parser.add_argument("--layers", default="none", help="none, all, or e.g. app,db")
    args = parser.parse_args()
    portal = create_app(layers=Layers.parse(args.layers))
    if portal.config.get("TOTP_SECRETS"):
        print("TOTP secrets for staff accounts (add to an authenticator app):")
        for name, secret in portal.config["TOTP_SECRETS"].items():
            print(f"  {name:12s} {secret}")
    # Local manual testing only: bound to localhost, debug mode off.
    portal.run(host="127.0.0.1", port=5000, debug=False)
