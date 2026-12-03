"""Step 3: the statistics and the H1 check behave correctly on known data."""

from __future__ import annotations

import numpy as np

from harness import RESPONSIBLE_LAYERS
from harness.latency import ENDPOINTS, Sample
from harness.matrix import MatrixCell
from harness.stats import analyse
from mediportal.config import Layers
from run_evaluation import check_h1


def synthetic_samples(data_cost_ms: float, reps: int = 30, seed: int = 1) -> list[Sample]:
    """Latency samples in which only the data layer has a real cost."""
    rng = np.random.default_rng(seed)
    samples = []
    for layers in Layers.all_combinations():
        for endpoint in ENDPOINTS:
            base = 2.0 + (data_cost_ms if layers.data else 0.0)
            for rep in range(reps):
                samples.append(Sample(layers, endpoint, rep, float(base + rng.normal(0, 0.2))))
    return samples


def test_factorial_analysis_finds_only_the_costly_layer():
    report = analyse(synthetic_samples(data_cost_ms=1.0))
    significant = {(e["layer"], e["endpoint"]) for e in report["main_effects"] if e["significant_bonferroni"]}
    assert significant == {("data", endpoint) for endpoint in ENDPOINTS}
    data_effects = [e["effect_ms"] for e in report["main_effects"] if e["layer"] == "data"]
    assert all(abs(effect - 1.0) < 0.1 for effect in data_effects)
    assert report["h2_supported"] is False


def test_h2_supported_when_no_layer_costs_anything():
    report = analyse(synthetic_samples(data_cost_ms=0.0))
    assert report["h2_supported"] is True


def test_h1_check_flags_an_inconsistent_configuration():
    def expected_cells():
        cells = []
        for layers in Layers.all_combinations():
            for key, responsible in RESPONSIBLE_LAYERS.items():
                protected = any(getattr(layers, name) for name in responsible)
                cells.append(MatrixCell(layers, key, 0 if protected else 5, 20))
        return cells

    assert all(ok == total == 16 for _, ok, total in check_h1(expected_cells()))

    # SQL injection succeeding although the db layer is active contradicts H1.
    broken = [
        MatrixCell(c.layers, c.attack_key, 3, 20)
        if c.attack_key == "sqli" and c.layers == Layers(db=True) else c
        for c in expected_cells()
    ]
    result = {key: (ok, total) for key, ok, total in check_h1(broken)}
    assert result["sqli"] == (15, 16)
    assert result["xss"] == (16, 16)
