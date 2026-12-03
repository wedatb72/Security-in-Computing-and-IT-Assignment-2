"""Response-time measurement of legitimate requests under each configuration.

Method:
    * one portal instance per configuration, created before timing starts, so
      that one-off set-up work (key generation, encryption of existing data)
      is not counted
    * three benign requests that exercise all four layers: a patient's record
      search, a clinician opening clinical notes, and a clinician opening a
      prescription (signature check)
    * `repetitions` measurements per configuration and request, after a short
      warm-up, in a randomised order (fixed seed) so that slow drift of the
      machine, such as CPU frequency changes, is spread over all
      configurations instead of biasing one of them
    * time.perf_counter_ns around the full request in the Flask test client

The device ping and the login are excluded: ping time is dominated by the
network and the ping program, and login time by the deliberately slow password
hash, both of which would hide the cost of the layers.
"""

from __future__ import annotations

import csv
import random
import time
from dataclasses import dataclass
from pathlib import Path

from attacks.base import ATTACKER_CLINICIAN, ATTACKER_PATIENT, Attack
from mediportal.app import create_app
from mediportal.config import LAYER_NAMES, Layers

ENDPOINTS = {
    "search": ("patient", "/patients/search?q=Nguyen"),
    "notes": ("clinician", "/patients/1/notes"),
    "prescription": ("clinician", "/prescriptions/1"),
}
WARM_UP = 5


@dataclass(frozen=True)
class Sample:
    layers: Layers
    endpoint: str
    repetition: int
    millis: float


def measure_latency(repetitions: int = 30, seed: int = 42, progress=None) -> list[Sample]:
    configs = Layers.all_combinations()
    clients = {}
    for layers in configs:
        app = create_app(layers=layers)
        patient = app.test_client()
        clinician = app.test_client()
        if not Attack.login(patient, *ATTACKER_PATIENT):
            raise RuntimeError(f"patient login failed under {layers.label()}")
        if not Attack.login_owned(clinician, app, *ATTACKER_CLINICIAN):
            raise RuntimeError(f"clinician login failed under {layers.label()}")
        clients[layers] = {"patient": patient, "clinician": clinician}
        for role, url in ENDPOINTS.values():          # warm-up, not recorded
            for _ in range(WARM_UP):
                clients[layers][role].get(url)

    plan = [
        (layers, endpoint, rep)
        for layers in configs
        for endpoint in ENDPOINTS
        for rep in range(repetitions)
    ]
    random.Random(seed).shuffle(plan)

    samples: list[Sample] = []
    for i, (layers, endpoint, rep) in enumerate(plan, start=1):
        role, url = ENDPOINTS[endpoint]
        client = clients[layers][role]
        start = time.perf_counter_ns()
        response = client.get(url)
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if response.status_code != 200:
            raise RuntimeError(f"{endpoint} returned {response.status_code} under {layers.label()}")
        samples.append(Sample(layers, endpoint, rep, elapsed))
        if progress and i % 200 == 0:
            progress(f"{i}/{len(plan)} requests timed")
    return samples


def write_latency_csv(samples: list[Sample], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["configuration", *LAYER_NAMES, "endpoint", "repetition", "millis"])
        for s in samples:
            writer.writerow(
                [s.layers.label(), *(int(getattr(s.layers, n)) for n in LAYER_NAMES),
                 s.endpoint, s.repetition, f"{s.millis:.4f}"]
            )
