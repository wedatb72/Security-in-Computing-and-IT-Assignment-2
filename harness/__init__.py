"""Evaluation harness: block matrix, latency measurement and statistics.

RESPONSIBLE_LAYERS records, for each attack, the layers whose controls are
designed to stop it (see README, "Defense-in-Depth layers"). Hypothesis H1 is
tested against this design: an attack must fail in every configuration in
which at least one of its responsible layers is active, and succeed only when
none of them is.
"""

RESPONSIBLE_LAYERS = {
    "sqli": ("app", "db", "data"),
    "xss": ("app", "db"),
    "cmdi": ("app", "os"),
    "stuffing": ("app",),
    "tampering": ("db", "data"),
}
