"""Statistical analysis of the latency samples.

Three analyses per endpoint:

1. One-way Analysis of Variance (ANOVA) across the 16 configurations, with
   eta squared as effect size. Kruskal-Wallis is reported as a robustness check
   because response times are usually right-skewed, and Levene's test shows
   whether the equal-variance assumption of ANOVA holds.
2. Tukey's honestly significant difference (HSD) test, reporting every
   configuration against the unprotected baseline ("none").
3. Main effects of the 2^4 full factorial design: for each layer, the mean
   difference between all configurations with and without it, tested with an
   F test against the within-cell error of the full model. This isolates the
   cost of each layer while averaging over the other three. Hypothesis H2 is
   decided on these tests with a Bonferroni correction over 4 layers x 3
   endpoints = 12 tests.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy import stats

from mediportal.config import LAYER_NAMES, Layers

from .latency import ENDPOINTS, Sample

ALPHA = 0.05
BONFERRONI_TESTS = len(LAYER_NAMES) * len(ENDPOINTS)


@dataclass
class OneWay:
    endpoint: str
    f: float
    p: float
    df_between: int
    df_within: int
    eta_squared: float
    kruskal_h: float
    kruskal_p: float
    levene_w: float
    levene_p: float


@dataclass
class VersusBaseline:
    endpoint: str
    configuration: str
    mean_ms: float
    diff_ms: float
    overhead_pct: float
    tukey_p: float


@dataclass
class MainEffect:
    endpoint: str
    layer: str
    mean_off_ms: float
    mean_on_ms: float
    effect_ms: float
    effect_pct: float
    f: float
    p: float
    partial_eta_squared: float
    significant_bonferroni: bool


def _groups(samples: list[Sample], endpoint: str) -> dict[Layers, np.ndarray]:
    groups: dict[Layers, list[float]] = {layers: [] for layers in Layers.all_combinations()}
    for s in samples:
        if s.endpoint == endpoint:
            groups[s.layers].append(s.millis)
    return {k: np.asarray(v) for k, v in groups.items()}


def one_way(samples: list[Sample], endpoint: str) -> OneWay:
    groups = list(_groups(samples, endpoint).values())
    f, p = stats.f_oneway(*groups)
    everything = np.concatenate(groups)
    grand = everything.mean()
    ss_between = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
    ss_total = ((everything - grand) ** 2).sum()
    h, kp = stats.kruskal(*groups)
    w, lp = stats.levene(*groups, center="median")
    return OneWay(
        endpoint, float(f), float(p), len(groups) - 1, len(everything) - len(groups),
        float(ss_between / ss_total), float(h), float(kp), float(w), float(lp),
    )


def versus_baseline(samples: list[Sample], endpoint: str) -> list[VersusBaseline]:
    groups = _groups(samples, endpoint)
    configs = list(groups)
    result = stats.tukey_hsd(*groups.values())
    base_index = configs.index(Layers())
    base_mean = groups[Layers()].mean()
    rows = []
    for i, layers in enumerate(configs):
        if i == base_index:
            continue
        mean = groups[layers].mean()
        rows.append(VersusBaseline(
            endpoint, layers.label(), float(mean), float(mean - base_mean),
            float(100 * (mean - base_mean) / base_mean), float(result.pvalue[base_index, i]),
        ))
    return rows


def main_effects(samples: list[Sample], endpoint: str) -> list[MainEffect]:
    groups = _groups(samples, endpoint)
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
        ss = total_n * effect ** 2 / 4          # sum of squares of a two-level factor
        f = ss / mse
        p = stats.f.sf(f, 1, df_error)
        effects.append(MainEffect(
            endpoint, name, float(off.mean()), float(on.mean()), float(effect),
            float(100 * effect / off.mean()), float(f), float(p),
            float(ss / (ss + sse)), bool(p < ALPHA / BONFERRONI_TESTS),
        ))
    return effects


def analyse(samples: list[Sample]) -> dict:
    report = {
        "alpha": ALPHA,
        "bonferroni_tests": BONFERRONI_TESTS,
        "alpha_corrected": ALPHA / BONFERRONI_TESTS,
        "one_way": [],
        "versus_baseline": [],
        "main_effects": [],
    }
    for endpoint in ENDPOINTS:
        report["one_way"].append(asdict(one_way(samples, endpoint)))
        report["versus_baseline"].extend(asdict(r) for r in versus_baseline(samples, endpoint))
        report["main_effects"].extend(asdict(r) for r in main_effects(samples, endpoint))
    significant = [e for e in report["main_effects"] if e["significant_bonferroni"] and e["effect_ms"] > 0]
    report["h2_supported"] = not significant
    report["h2_significant_layers"] = sorted({(e["layer"], e["endpoint"]) for e in significant})
    return report


def write_report(report: dict, json_path: Path, md_path: Path) -> None:
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def fmt_p(p: float) -> str:
        return "< 0.001" if p < 0.001 else f"{p:.3f}"

    lines = ["# Latency analysis", ""]
    lines += ["## One-way ANOVA across the 16 configurations", "",
              "| Endpoint | F | df | p | eta squared | Kruskal-Wallis p | Levene p |",
              "|---|---|---|---|---|---|---|"]
    for r in report["one_way"]:
        lines.append(
            f"| {r['endpoint']} | {r['f']:.2f} | {r['df_between']}, {r['df_within']} | {fmt_p(r['p'])} "
            f"| {r['eta_squared']:.3f} | {fmt_p(r['kruskal_p'])} | {fmt_p(r['levene_p'])} |"
        )
    lines += ["", "## Main effect of each layer (2^4 factorial design)", "",
              f"Bonferroni-corrected alpha = {report['alpha']} / {report['bonferroni_tests']} "
              f"= {report['alpha_corrected']:.4f}", "",
              "| Endpoint | Layer | Mean off (ms) | Mean on (ms) | Effect (ms) | Effect (%) | F(1, df) | p | Partial eta squared | Significant |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for e in report["main_effects"]:
        lines.append(
            f"| {e['endpoint']} | {e['layer']} | {e['mean_off_ms']:.3f} | {e['mean_on_ms']:.3f} "
            f"| {e['effect_ms']:+.3f} | {e['effect_pct']:+.1f} | {e['f']:.2f} | {fmt_p(e['p'])} "
            f"| {e['partial_eta_squared']:.3f} | {'yes' if e['significant_bonferroni'] else 'no'} |"
        )
    lines += ["", "## Each configuration against the baseline (Tukey HSD)", "",
              "| Endpoint | Configuration | Mean (ms) | Difference (ms) | Overhead (%) | Tukey p |",
              "|---|---|---|---|---|---|"]
    for r in report["versus_baseline"]:
        lines.append(
            f"| {r['endpoint']} | {r['configuration']} | {r['mean_ms']:.3f} | {r['diff_ms']:+.3f} "
            f"| {r['overhead_pct']:+.1f} | {fmt_p(r['tukey_p'])} |"
        )
    verdict = (
        "H2 supported: no layer adds a statistically significant delay."
        if report["h2_supported"]
        else "H2 rejected for: "
        + ", ".join(f"{layer} on {endpoint}" for layer, endpoint in report["h2_significant_layers"])
    )
    lines += ["", f"**{verdict}**", ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
