"""Full evaluation of MediPortal's Defense-in-Depth design.

Steps:
    1. Block matrix: 5 attacks x 20 payloads x 16 layer configurations
    2. Hypothesis H1: each attack fails whenever one of its responsible layers
       is active, and succeeds otherwise
    3. Latency of legitimate requests under every configuration
    4. Statistics: one-way ANOVA, Tukey HSD, factorial main effects (H2)
    5. Robustness checks: log scale, medians, extreme values
    6. Figures and CSV/Markdown/JSON files in the results/ folder

Usage:
    python run_evaluation.py                  # 30 repetitions, seed 42
    python run_evaluation.py --reps 50 --seed 7
"""

from __future__ import annotations

import argparse
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from attacks import ALL_ATTACKS
from harness import RESPONSIBLE_LAYERS
from harness.latency import measure_latency, write_latency_csv
from harness.matrix import redundancy_report, run_matrix, write_matrix_csv, write_payload_csv
from harness.plots import plot_latency, plot_matrix
from harness.robustness import analyse_robustness, write_robustness
from harness.stats import analyse, write_report
from mediportal.config import Layers

RESULTS = Path(__file__).parent / "results"


def check_h1(cells) -> list[tuple[str, int, int]]:
    """Return (attack, configurations consistent with H1, total configurations)."""
    rows = []
    for attack in ALL_ATTACKS:
        responsible = RESPONSIBLE_LAYERS[attack.key]
        consistent = 0
        mine = [c for c in cells if c.attack_key == attack.key]
        for c in mine:
            protected = any(getattr(c.layers, name) for name in responsible)
            if (protected and c.succeeded == 0) or (not protected and c.succeeded > 0):
                consistent += 1
        rows.append((attack.key, consistent, len(mine)))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate all 16 layer configurations.")
    parser.add_argument("--reps", type=int, default=30, help="latency repetitions per configuration")
    parser.add_argument("--seed", type=int, default=42, help="seed for the randomised run order")
    args = parser.parse_args()

    console = Console()
    RESULTS.mkdir(exist_ok=True)
    started = time.perf_counter()

    # 1-2 ------------------------------------------------------------ matrix
    with console.status("Running 1,600 attack payloads against 16 configurations...") as status:
        cells, raw = run_matrix(progress=lambda msg: status.update(f"Attacking: {msg}"))
    write_matrix_csv(cells, RESULTS / "matrix.csv")
    write_payload_csv(raw, RESULTS / "payload_results.csv")
    plot_matrix(cells, RESULTS / "matrix_heatmap.png")

    configs = Layers.all_combinations()
    table = Table(title="Successful payloads (of 20) per configuration")
    table.add_column("Layers")
    for attack in ALL_ATTACKS:
        table.add_column(attack.key, justify="right")
    for layers in configs:
        row = [layers.label()]
        for attack in ALL_ATTACKS:
            cell = next(c for c in cells if c.layers == layers and c.attack_key == attack.key)
            colour = "red" if cell.succeeded else "green"
            row.append(f"[{colour}]{cell.succeeded}[/{colour}]")
        table.add_row(*row)
    console.print(table)

    blockers = redundancy_report(cells)
    console.print("\n[bold]Layers that stop each attack on their own[/bold]")
    for attack in ALL_ATTACKS:
        names = blockers[attack.key]
        note = "" if len(names) >= 2 else "  [yellow](single point of failure)[/yellow]"
        console.print(f"  {attack.title:30s} {', '.join(names) or '-'}{note}")

    h1 = check_h1(cells)
    h1_ok = all(consistent == total for _, consistent, total in h1)
    console.print("\n[bold]H1[/bold] (blocked if and only if a responsible layer is active): "
                  + ("[green]supported[/green]" if h1_ok else "[red]rejected[/red]"))
    for key, consistent, total in h1:
        console.print(f"  {key:10s} {consistent}/{total} configurations consistent")

    # 3-4 ----------------------------------------------------------- latency
    with console.status("Measuring response times...") as status:
        samples = measure_latency(args.reps, args.seed, progress=lambda m: status.update(m))
    write_latency_csv(samples, RESULTS / "latency.csv")
    plot_latency(samples, RESULTS / "latency_boxplot.png")
    report = analyse(samples)
    report["h1_supported"] = h1_ok
    report["environment"] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "repetitions": args.reps,
        "seed": args.seed,
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    write_report(report, RESULTS / "stats.json", RESULTS / "stats.md")

    effects = Table(title="Main effect of each layer on response time (2^4 factorial ANOVA)")
    for column in ("Endpoint", "Layer", "Effect (ms)", "Effect (%)", "F", "p", "Significant*"):
        effects.add_column(column)
    for e in report["main_effects"]:
        effects.add_row(
            e["endpoint"], e["layer"], f"{e['effect_ms']:+.3f}", f"{e['effect_pct']:+.1f}",
            f"{e['f']:.1f}", "< 0.001" if e["p"] < 0.001 else f"{e['p']:.3f}",
            "[red]yes[/red]" if e["significant_bonferroni"] else "no",
        )
    console.print()
    console.print(effects)
    console.print(f"* Bonferroni-corrected alpha = {report['alpha_corrected']:.4f}")
    console.print("[bold]H2[/bold] (no layer adds a significant delay): "
                  + ("[green]supported[/green]" if report["h2_supported"] else "[red]rejected[/red]"))

    robust = analyse_robustness(samples)
    write_robustness(robust, RESULTS / "robustness.json", RESULTS / "robustness.md")
    def pairs(items):
        return ", ".join(f"{layer} on {endpoint}" for layer, endpoint in items) or "none"
    console.print(f"Robustness, significant on the log scale: {pairs(robust['significant_log'])}")
    console.print(f"Robustness, significant in the medians:   {pairs(robust['significant_median'])}")

    console.print(f"\nResults written to {RESULTS}/  ({time.perf_counter() - started:.0f} s)")


if __name__ == "__main__":
    main()
