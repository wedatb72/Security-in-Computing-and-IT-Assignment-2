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
python run_review_checks.py               # weaknesses outside the payload sets (see Limitations)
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
| `app` | Search allow-list, output encoding, CSP and security headers, device allow-list, login throttling (5 failures / 15 min), TOTP MFA for staff | 1, 2, 3, 4 |
| `os` | `ping` without a shell (argument list), option-injection guard, absolute program path, minimal environment, timeout | 3 |
| `db` | Parameterised queries, read-only connections, plain-text trigger on notes, append-only prescriptions | 1, 2, 5 (UPDATE and DELETE only) |
| `data` | AES-256-GCM diagnosis encryption with per-patient HKDF keys and key-release check, Ed25519 prescription signatures, SHA-256 hash-chained audit log | 1 (diagnoses only), 5 |

Measured with 20 payloads per attack, every attack except credential stuffing is
stopped by at least two independent layers. Credential stuffing depends on the
application layer alone (throttling and MFA are both application controls).
A code review after the measured run found two bypasses outside the payload
sets (see Limitations). Against them, only SQL injection, stored XSS and command
injection keep two independent layers; insider tampering rests on the data layer.

## Limitations

`run_review_checks.py` reproduces the first five points.

- With only the data layer active, SQL injection still reveals other columns:
  only diagnoses are encrypted. A UNION payload that puts password hashes or
  other patients' prescriptions outside the diagnosis column leaks them, and
  names leak as well. The 20 payloads place hashes only in the diagnosis column.
- The append-only trigger does not stop `INSERT OR REPLACE` (SQLite does not
  fire DELETE triggers for REPLACE unless recursive triggers are on) or a forged
  new prescription. Only the data layer's signature detects both. A trigger that
  refuses an INSERT with an existing id would close the REPLACE bypass.
- The audit hash chain uses no key. An insider who can write the database can
  edit an entry and recompute every later hash. It also does not detect the
  removal of the newest entries. Fixes: HMAC-SHA256 and an external anchor.
- A successful login resets the throttle counter of its address, so an attacker
  with an own account can keep guessing. There is no per-account limit.
- A TOTP code is accepted more than once within its time step.
- Credential stuffing results depend on the list: both valid pairs belong to
  staff, so TOTP alone blocks them. A valid patient pair would pass the
  application layer if it came before the throttle took effect.
- Most of the data layer's latency comes from writing one audit entry (INSERT
  and commit) per search or prescription request, not from cryptography.
- Keys are generated per instance and held in memory. A real deployment would
  keep them in a hardware security module or key management service.
- Running the portal as an unprivileged operating system user is part of the
  design but is not automated here, because it needs administrator rights.

## Layout

```
mediportal/      Flask application, database seed, templates, layer config
mediportal/layers/  app_layer, os_layer, db_layer, data_layer
harness/         block matrix, latency measurement, statistics, figures
run_evaluation.py   full evaluation, writes results/
run_review_checks.py  bypasses and cost breakdown found in the code review
attacks/         one module per attack + payload files
tests/           pytest suite
run_attacks.py   command-line attack runner
```
