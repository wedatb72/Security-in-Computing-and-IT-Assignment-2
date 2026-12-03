"""Replay all five attacks against the portal and print the results.

Usage:
    python run_attacks.py                      # all layers off (vulnerable)
    python run_attacks.py --layers all         # all layers on
    python run_attacks.py --layers app,db -v   # chosen layers, one line per payload
"""

from __future__ import annotations

import argparse
import time

from rich.console import Console
from rich.table import Table

from attacks import ALL_ATTACKS
from mediportal.app import create_app
from mediportal.config import Layers


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay the MediPortal attack payloads.")
    parser.add_argument("--layers", default="none", help="none, all, or e.g. app,db (default: none)")
    parser.add_argument("-v", "--verbose", action="store_true", help="show every payload")
    args = parser.parse_args()
    layers = Layers.parse(args.layers)

    console = Console()
    console.print(f"[bold]MediPortal attack run[/bold]  active layers: [bold]{layers.label()}[/bold]\n")

    summary = Table(title="Attack results per payload set")
    for column in ("#", "Attack", "STRIDE", "Succeeded", "Failed", "Verdict"):
        summary.add_column(column)

    started = time.perf_counter()
    for number, attack in enumerate(ALL_ATTACKS, start=1):
        results = attack.run_all(lambda: create_app(layers=layers))
        succeeded = sum(r.success for r in results)
        verdict = "[red]VULNERABLE[/red]" if succeeded else "[green]PROTECTED[/green]"
        summary.add_row(
            str(number), attack.title, attack.stride,
            str(succeeded), str(len(results) - succeeded), verdict,
        )
        if args.verbose:
            console.print(f"[bold]{number}. {attack.title}[/bold]")
            for r in results:
                mark = "[red]SUCCESS[/red]" if r.success else "[green]failed [/green]"
                shown = r.payload.replace("\n", "\\n")
                console.print(f"  {mark}  {shown}  [dim]({r.evidence})[/dim]", markup=True, highlight=False)
            console.print()

    console.print(summary)
    console.print(f"\nFinished in {time.perf_counter() - started:.1f} s")


if __name__ == "__main__":
    main()
