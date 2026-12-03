"""Figures for the report: the block matrix heatmap and the latency boxplots."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # render to files, no window needed
import matplotlib.pyplot as plt
import numpy as np

from attacks import ALL_ATTACKS
from mediportal.config import Layers

from .latency import ENDPOINTS, Sample
from .matrix import MatrixCell


def plot_matrix(cells: list[MatrixCell], path: Path) -> None:
    configs = Layers.all_combinations()
    attacks = [a.key for a in ALL_ATTACKS]
    titles = [a.title.replace("Stored cross-site scripting", "Stored XSS") for a in ALL_ATTACKS]
    grid = np.zeros((len(configs), len(attacks)))
    for c in cells:
        grid[configs.index(c.layers), attacks.index(c.attack_key)] = c.succeeded / c.total

    fig, ax = plt.subplots(figsize=(7.5, 7))
    image = ax.imshow(grid, cmap="Reds", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(attacks)), titles, rotation=30, ha="right")
    ax.set_yticks(range(len(configs)), [c.label() for c in configs])
    for i in range(len(configs)):
        for j in range(len(attacks)):
            cell = next(c for c in cells if c.layers == configs[i] and c.attack_key == attacks[j])
            ax.text(j, i, f"{cell.succeeded}/{cell.total}", ha="center", va="center", fontsize=8,
                    color="white" if grid[i, j] > 0.6 else "black")
    ax.set_xlabel("Attack")
    ax.set_ylabel("Active Defense-in-Depth layers")
    ax.set_title("Successful payloads per attack and layer configuration")
    fig.colorbar(image, ax=ax, label="Share of payloads that succeeded")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_latency(samples: list[Sample], path: Path) -> None:
    configs = Layers.all_combinations()
    fig, axes = plt.subplots(len(ENDPOINTS), 1, figsize=(9, 9), sharex=True)
    for ax, endpoint in zip(axes, ENDPOINTS):
        data = [[s.millis for s in samples if s.endpoint == endpoint and s.layers == c] for c in configs]
        ax.boxplot(data, showfliers=False)
        ax.set_ylabel("ms")
        ax.set_title(f"Response time: {endpoint}", fontsize=10)
        ax.grid(axis="y", alpha=0.3)
    axes[-1].set_xticks(range(1, len(configs) + 1), [c.label() for c in configs], rotation=60, ha="right")
    axes[-1].set_xlabel("Active Defense-in-Depth layers")
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
