"""Block matrix: every attack payload against every layer configuration.

For each of the 2^4 = 16 configurations and each of the five attacks, all 20
payloads are replayed against fresh portal instances. The result answers two
questions from the concept note:

    * Which layer stops which attack?
    * Does a second layer still stop an attack when the primary layer is off?
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from attacks import ALL_ATTACKS
from attacks.base import AttackResult
from mediportal.app import create_app
from mediportal.config import LAYER_NAMES, Layers


@dataclass(frozen=True)
class MatrixCell:
    layers: Layers
    attack_key: str
    succeeded: int
    total: int

    @property
    def blocked(self) -> int:
        return self.total - self.succeeded


def run_matrix(progress=None) -> tuple[list[MatrixCell], list[tuple[Layers, AttackResult]]]:
    """Run all payloads against all configurations.

    Returns the aggregated cells and the raw per-payload results.
    `progress` is an optional callable that receives a short status string.
    """
    cells: list[MatrixCell] = []
    raw: list[tuple[Layers, AttackResult]] = []
    for layers in Layers.all_combinations():
        for attack in ALL_ATTACKS:
            if progress:
                progress(f"{layers.label():>15}  {attack.title}")
            results = attack.run_all(lambda: create_app(layers=layers))
            raw.extend((layers, r) for r in results)
            cells.append(
                MatrixCell(layers, attack.key, sum(r.success for r in results), len(results))
            )
    return cells, raw


def redundancy_report(cells: list[MatrixCell]) -> dict[str, list[str]]:
    """For each attack, list the layers that block it completely on their own."""
    report: dict[str, list[str]] = {}
    for attack in ALL_ATTACKS:
        blockers = []
        for name in LAYER_NAMES:
            single = Layers(**{n: (n == name) for n in LAYER_NAMES})
            cell = next(c for c in cells if c.layers == single and c.attack_key == attack.key)
            if cell.succeeded == 0:
                blockers.append(name)
        report[attack.key] = blockers
    return report


def write_matrix_csv(cells: list[MatrixCell], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["configuration", *LAYER_NAMES, "attack", "succeeded", "blocked", "total"])
        for c in cells:
            writer.writerow(
                [c.layers.label(), *(int(getattr(c.layers, n)) for n in LAYER_NAMES),
                 c.attack_key, c.succeeded, c.blocked, c.total]
            )


def write_payload_csv(raw: list[tuple[Layers, AttackResult]], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["configuration", "attack", "payload", "success", "evidence"])
        for layers, r in raw:
            writer.writerow(
                [layers.label(), r.attack, r.payload.replace("\n", "\\n"), int(r.success), r.evidence]
            )
