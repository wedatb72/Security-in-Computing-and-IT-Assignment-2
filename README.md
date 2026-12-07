# MediPortal

MediPortal is a deliberately vulnerable hospital patient portal written for
COSC2539 Assignment 2. It is used to study five attacks and a Defense-in-Depth
design whose layers can be switched on and off.

**Warning:** the code contains intentional vulnerabilities, including OS command
injection. Run it only on your own machine, bound to 127.0.0.1, and never expose
it to a network.

## Status

| Step | Content | State |
|---|---|---|
| 1 | Vulnerable baseline and five attack scripts | done |
| 2 | Security layers (app, os, db, data) with on/off switches | done |
| 3 | Evaluation harness: 16 configurations, block matrix, ANOVA | done |
| 4 | Presentation (recorded video) | done |
| 5 | Four fixes from the code review, second measured run | done |

## Setup (macOS, Python 3.11 or newer)

```bash
git clone https://github.com/wedatb72/Security-in-Computing-and-IT-Assignment-2.git
cd Security-in-Computing-and-IT-Assignment-2
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python run_attacks.py                     # all layers off: every attack succeeds
python run_attacks.py --layers all        # all layers on: every attack is blocked
python run_attacks.py --layers os,db -v   # any combination, one line per payload
python -m pytest -q                       # automated tests
python -m mediportal.app --layers all     # portal in the browser: http://127.0.0.1:5000
python run_evaluation.py                  # full evaluation, about 1 to 2 minutes
python run_robustness.py                  # robustness checks on an existing results/latency.csv
python run_review_checks.py               # weaknesses found in the code review and their current state
```

## Evaluation (`run_evaluation.py`)

1. **Block matrix:** 5 attacks x 20 payloads x 16 layer configurations (1,600 runs).
2. **H1:** every attack fails if and only if at least one of its responsible
   layers is active (`harness/__init__.py`, `RESPONSIBLE_LAYERS`).
3. **Latency:** three legitimate requests (patient search, clinical notes,
   prescription), 30 repetitions per configuration, randomised order, seed 42.
4. **Statistics:** one-way ANOVA with eta squared, Kruskal-Wallis and Levene as
   checks, Tukey HSD against the baseline, and the main effect of each layer in
   the 2^4 factorial design. **H2** (no layer adds a significant delay) is
   decided on the main effects with a Bonferroni correction (12 tests).
5. **Robustness** (`harness/robustness.py`): the same main effects on
   log-transformed response times, medians with Mann-Whitney U tests, Levene on
   the log scale, and a list of extreme values (Q3 + 3 x IQR per configuration),
   which are reported but never removed.

Output in `results/`: `matrix.csv`, `payload_results.csv`, `latency.csv`,
`stats.md`, `stats.json` (including Python version and platform),
`robustness.md`, `robustness.json`,
`matrix_heatmap.png` and `latency_boxplot.png`.

`results/before_fixes/` keeps the first measured run (macOS, 1 December 2026)
from before the four fixes described under Limitations, so that both runs can be
compared. Its `review_checks.txt` is the output of `run_review_checks.py` before
the fixes (Linux container, 4 December 2026).

Test accounts (synthetic): `an.patient` / `Mango#Tree91` (patient),
`dr.nguyen` / `Pho-Saigon-2024` (clinician), `admin` / `Admin@MediPortal1` (admin).
With the application layer on, staff accounts also need a TOTP code. The portal
prints each staff secret at start-up; add it to an authenticator app.

## Attacks and success criteria

| # | Attack | Feature | Success criterion (oracle) |
|---|---|---|---|
| 1 | SQL injection | `/patients/search` | A patient sees another patient's canary marker or a password hash |
| 2 | Stored XSS | `/patients/<id>/notes` | The note is rendered unescaped and no CSP blocks inline script |
| 3 | OS command injection | `/devices/ping` | The canary file `pwned.txt` appears in the working directory |
| 4 | Credential stuffing | `/login` | A leaked username/password pair yields a session |
| 5 | Insider tampering | `/prescriptions/<id>` | A row changed directly in SQLite is shown without an integrity alert |

Each attack has 20 payloads in `attacks/payloads/`. All patient data is synthetic.

## Defense-in-Depth layers

| Layer | Controls | Attacks it stops on its own |
|---|---|---|
| `app` | Search allow-list, output encoding, CSP and security headers, device allow-list, login throttling (5 failures per address and 10 per account in 15 min), single-use TOTP codes for staff | 1, 2, 3, 4 |
| `os` | `ping` without a shell (argument list), option-injection guard, absolute program path, minimal environment, timeout | 3 |
| `db` | Parameterised queries, read-only connections, plain-text trigger on notes, append-only prescriptions (no UPDATE, DELETE or REPLACE) | 1, 2, 5 (not forged new rows) |
| `data` | AES-256-GCM diagnosis encryption with per-patient HKDF keys and key-release check, Ed25519 prescription signatures, HMAC-SHA256 chained audit log | 1 (diagnoses only), 5 |

Measured with 20 payloads per attack, every attack except credential stuffing is
stopped by at least two independent layers. Credential stuffing depends on the
application layer alone (throttling and MFA are both application controls).
A code review after the first measured run found two bypasses outside the
payload sets. The REPLACE bypass of the database layer is now fixed, but a
forged new prescription still passes it, and the data layer still protects
only diagnoses. Against these, SQL injection, stored XSS and command injection
keep two independent layers; insider tampering rests on the data layer.

## Fixes after the code review

A code review after the first measured run found five weaknesses outside the
payload sets. Four are fixed; `run_review_checks.py` shows the state of all five.

1. **REPLACE bypass (db):** a third trigger refuses an INSERT that reuses an
   existing prescription id. Before, `INSERT OR REPLACE` deleted the old row
   without firing the DELETE trigger (SQLite fires it on REPLACE only when
   recursive triggers are on).
2. **Throttle reset (app):** a successful login no longer resets the counter of
   its address, so an attacker with an own account cannot keep guessing. A
   per-account limit (10 failures in 15 minutes) was added.
3. **TOTP reuse (app):** the last accepted time step is stored per account, so
   each code works only once (RFC 6238, Section 5.2).
4. **Unkeyed audit chain (data):** entries are chained with HMAC-SHA256 under a
   per-instance key instead of plain SHA-256, so an insider who can write the
   database but does not hold the key cannot recompute the chain.

## Limitations

- With only the data layer active, SQL injection still reveals other columns:
  only diagnoses are encrypted. A UNION payload that puts password hashes or
  other patients' prescriptions outside the diagnosis column leaks them, and
  names leak as well. The 20 payloads place hashes only in the diagnosis column.
  This is not fixed.
- A forged new prescription passes the database layer, because inserts must be
  allowed. Only the data layer's signature detects it.
- The audit chain does not detect the removal of the newest entries; that needs
  an anchor outside the database.
- The per-account limit lets anyone who knows a username lock that account for
  15 minutes (T8).
- Credential stuffing results depend on the list: both valid pairs belong to
  staff, so TOTP alone blocks them. A valid patient pair would pass the
  application layer if it came before the throttle took effect.
- Most of the data layer's latency comes from writing one audit entry (INSERT
  and commit) per search or prescription request, not from cryptography.
- Keys, including the audit key, are generated per instance and held in memory.
  A real deployment would keep them in a hardware security module or key
  management service.
- Running the portal as an unprivileged operating system user is part of the
  design but is not automated here, because it needs administrator rights.

## Layout

```
mediportal/      Flask application, database seed, templates, layer config
mediportal/layers/  app_layer, os_layer, db_layer, data_layer
harness/         block matrix, latency measurement, statistics, figures
run_evaluation.py   full evaluation, writes results/
run_review_checks.py  state of the code-review findings and cost breakdown
attacks/         one module per attack + payload files
tests/           pytest suite
run_attacks.py   command-line attack runner
```
