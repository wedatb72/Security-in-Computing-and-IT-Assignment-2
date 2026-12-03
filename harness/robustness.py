"""Robustness checks for the latency analysis.

Response times are right-skewed and contain rare, very slow requests caused by
the operating system (scheduling, garbage collection) rather than by a
security layer. A single such request can move a mean by several hundred per
cent, so the parametric results in stats.py are checked in two ways:

1. Factorial main effects on log-transformed response times. On the log scale
   an effect is multiplicative and a single extreme value has far less weight.
   The effect is reported back on the original scale as a ratio in per cent:
   100 * (exp(effect on log scale) - 1).
2. A distribution-free comparison per layer: the median with and without the
   layer, and a two-sided Mann-Whitney U test of the two groups. The design is
   balanced, so each layer's "on" and "off" groups contain every combination
   of the other three layers equally often.

Both checks use the same Bonferroni correction as H2 (4 layers x 3 endpoints).
Extreme values are reported, not removed: the rule used to flag them is the
"far out" fence of Tukey's box plot, Q3 + 3 * IQR within a configuration.
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy import stats

from mediportal.config import LAYER_NAMES, Layers

from .latency import ENDPOINTS, Sample
from .stats import ALPHA, BONFERRONI_TESTS, _groups

FAR_OUT_FACTOR = 3.0


@dataclass
class LogEffect:
    endpoint: str
    layer: str
    ratio_pct: float
    f: float
    p: float
    significant_bonferroni: bool


@dataclass
class MedianEffect:
    endpoint: str
    layer: str
    median_off_ms: float
    median_on_ms: float
    diff_ms: float
    diff_pct: float
    mann_whitney_u: float
    p: float
    significant_bonferroni: bool


@dataclass
class ExtremeValue:
    endpoint: str
    configuration: str
    repetition: int
    millis: float
    cell_median_ms: float
    times_median: float


def read_latency_csv(path: Path) -> list[Sample]:
    """Read a latency.csv written by harness.latency.write_latency_csv."""
    samples = []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            layers = Layers(**{name: row[name] == "1" for name in LAYER_NAMES})
            samples.append(Sample(layers, row["endpoint"], int(row["repetition"]), float(row["millis"])))
    return samples


def log_main_effects(samples: list[Sample], endpoint: str) -> list[LogEffect]:
    groups = {k: np.log(v) for k, v in _groups(samples, endpoint).items()}
    sizes = {len(g) for g in groups.values()}
    if len(sizes) != 1:
        raise ValueError("The factorial analysis needs the same number of samples per configuration.")
    n = sizes.pop()
    total_n = n * len(groups)
    sse = sum(((g - g.mean()) ** 2).sum() for g in groups.values())
    df_error = len(groups) * (n - 1)
    mse = sse / df_error
    effects = []
    for name in LAYER_NAMES:
        on = np.concatenate([g for k, g in groups.items() if getattr(k, name)])
        off = np.concatenate([g for k, g in groups.items() if not getattr(k, name)])
        effect = on.mean() - off.mean()
        f = (total_n * effect ** 2 / 4) / mse
        p = stats.f.sf(f, 1, df_error)
        effects.append(LogEffect(
            endpoint, name, float(100 * (np.exp(effect) - 1)), float(f), float(p),
            bool(p < ALPHA / BONFERRONI_TESTS),
        ))
    return effects


def median_effects(samples: list[Sample], endpoint: str) -> list[MedianEffect]:
    groups = _groups(samples, endpoint)
    effects = []
    for name in LAYER_NAMES:
        on = np.concatenate([g for k, g in groups.items() if getattr(k, name)])
        off = np.concatenate([g for k, g in groups.items() if not getattr(k, name)])
        u, p = stats.mannwhitneyu(on, off, alternative="two-sided")
        m_on, m_off = float(np.median(on)), float(np.median(off))
        effects.append(MedianEffect(
            endpoint, name, m_off, m_on, m_on - m_off, 100 * (m_on - m_off) / m_off,
            float(u), float(p), bool(p < ALPHA / BONFERRONI_TESTS),
        ))
    return effects


def extreme_values(samples: list[Sample], endpoint: str) -> list[ExtremeValue]:
    """Flag values above Q3 + 3 * IQR of their own configuration."""
    found = []
    for layers in Layers.all_combinations():
        cell = [s for s in samples if s.endpoint == endpoint and s.layers == layers]
        values = np.array([s.millis for s in cell])
        q1, q3 = np.percentile(values, [25, 75])
        fence = q3 + FAR_OUT_FACTOR * (q3 - q1)
        median = float(np.median(values))
        for s in cell:
            if s.millis > fence:
                found.append(ExtremeValue(endpoint, layers.label(), s.repetition, s.millis,
                                          median, s.millis / median))
    return found


def analyse_robustness(samples: list[Sample]) -> dict:
    report = {"alpha_corrected": ALPHA / BONFERRONI_TESTS, "log_effects": [], "median_effects": [],
              "levene_log": [], "extreme_values": [],
              "n_per_endpoint": {ep: sum(1 for s in samples if s.endpoint == ep) for ep in ENDPOINTS}}
    for endpoint in ENDPOINTS:
        report["log_effects"].extend(asdict(e) for e in log_main_effects(samples, endpoint))
        report["median_effects"].extend(asdict(e) for e in median_effects(samples, endpoint))
        w, p = stats.levene(*[np.log(g) for g in _groups(samples, endpoint).values()], center="median")
        report["levene_log"].append({"endpoint": endpoint, "w": float(w), "p": float(p)})
        report["extreme_values"].extend(asdict(e) for e in extreme_values(samples, endpoint))
    report["significant_log"] = sorted(
        (e["layer"], e["endpoint"]) for e in report["log_effects"]
        if e["significant_bonferroni"] and e["ratio_pct"] > 0)
    report["significant_median"] = sorted(
        (e["layer"], e["endpoint"]) for e in report["median_effects"]
        if e["significant_bonferroni"] and e["diff_ms"] > 0)
    return report


def write_robustness(report: dict, json_path: Path, md_path: Path) -> None:
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def fmt_p(p: float) -> str:
        return "< 0.001" if p < 0.001 else f"{p:.3f}"

    lines = ["# Robustness checks for the latency analysis", "",
             f"Bonferroni-corrected alpha = {report['alpha_corrected']:.4f} (12 tests per check)", "",
             "## Main effects on log-transformed response times (2^4 factorial)", "",
             "| Endpoint | Layer | Ratio on/off (%) | F | p | Significant |", "|---|---|---|---|---|---|"]
    for e in report["log_effects"]:
        lines.append(f"| {e['endpoint']} | {e['layer']} | {e['ratio_pct']:+.1f} | {e['f']:.2f} "
                     f"| {fmt_p(e['p'])} | {'yes' if e['significant_bonferroni'] else 'no'} |")
    lines += ["", "## Medians with and without each layer (Mann-Whitney U)", "",
              "| Endpoint | Layer | Median off (ms) | Median on (ms) | Difference (ms) | Difference (%) | U | p | Significant |",
              "|---|---|---|---|---|---|---|---|---|"]
    for e in report["median_effects"]:
        lines.append(f"| {e['endpoint']} | {e['layer']} | {e['median_off_ms']:.3f} | {e['median_on_ms']:.3f} "
                     f"| {e['diff_ms']:+.3f} | {e['diff_pct']:+.1f} | {e['mann_whitney_u']:.0f} "
                     f"| {fmt_p(e['p'])} | {'yes' if e['significant_bonferroni'] else 'no'} |")
    lines += ["", "## Levene's test on log-transformed response times", "",
              "| Endpoint | W | p |", "|---|---|---|"]
    for r in report["levene_log"]:
        lines.append(f"| {r['endpoint']} | {r['w']:.2f} | {fmt_p(r['p'])} |")
    lines += ["", f"## Extreme values (above Q3 + {FAR_OUT_FACTOR:g} x IQR of their configuration)", "",
              "None were removed from any analysis. Response times vary very little within a "
              "configuration, so the fence is tight and flags many harmless values; the five "
              "largest are shown here and all of them are in robustness.json.", ""]
    for endpoint in ENDPOINTS:
        count = sum(1 for e in report["extreme_values"] if e["endpoint"] == endpoint)
        lines.append(f"- {endpoint}: {count} of {report['n_per_endpoint'][endpoint]} values flagged")
    lines += ["", "| Endpoint | Configuration | Repetition | ms | Cell median (ms) | x median |",
              "|---|---|---|---|---|---|"]
    for e in sorted(report["extreme_values"], key=lambda e: -e["times_median"])[:5]:
        lines.append(f"| {e['endpoint']} | {e['configuration']} | {e['repetition']} | {e['millis']:.3f} "
                     f"| {e['cell_median_ms']:.3f} | {e['times_median']:.1f} |")

    def verdict(pairs) -> str:
        return ", ".join(f"{layer} on {endpoint}" for layer, endpoint in pairs) or "none"

    lines += ["", f"**Significant delays on the log scale:** {verdict(report['significant_log'])}",
              "", f"**Significant delays in the medians:** {verdict(report['significant_median'])}", ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
