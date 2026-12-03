"""Robustness checks on an existing latency.csv, without measuring again.

Usage:
    python run_robustness.py                       # reads results/latency.csv
    python run_robustness.py path/to/latency.csv   # writes next to that file
"""

from __future__ import annotations

import argparse
from pathlib import Path

from harness.robustness import analyse_robustness, read_latency_csv, write_robustness


def main() -> None:
    parser = argparse.ArgumentParser(description="Log-scale and median checks of the latency results.")
    parser.add_argument("csv", nargs="?", default=Path(__file__).parent / "results" / "latency.csv", type=Path)
    args = parser.parse_args()
    report = analyse_robustness(read_latency_csv(args.csv))
    folder = args.csv.parent
    write_robustness(report, folder / "robustness.json", folder / "robustness.md")
    print((folder / "robustness.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
