import numpy as np
import pandas as pd
from sc401_pipeline.use_cases.train_baseline_phase2 import train_and_evaluate_baseline


def test_train_and_evaluate_baseline() -> None:
    rng = np.random.default_rng(123)
    n = 40
    dist = np.linspace(150.0, 2200.0, n)
    stops = np.clip(np.round(10.0 - dist / 280.0 + rng.normal(0, 0.8, n)), 0, 12)
    trips = stops * 35.0 + rng.normal(0, 15.0, n)
    bairros = [f"Bairro_{i % 6}" for i in range(n)]

    df = pd.DataFrame(
        {
            "cd_setor": [f"42054070500{i:04d}" for i in range(n)],
            "nm_bairro": bairros,
            "dist_sc401_m": dist,
            "stops_within_500m": stops,
            "pop_total": rng.integers(300, 1200, n),
            "area_km2": np.round(rng.uniform(0.1, 0.8, n), 4),
            "pop_density_km2": rng.uniform(500, 4500, n),
            "trips_within_500m": np.maximum(0.0, trips),
        }
    )

    report = train_and_evaluate_baseline(df, target_variable="trips_within_500m", n_blocks=4)
    assert report.target_variable == "trips_within_500m"
    assert report.n_samples == n
    assert report.dummy_median.rmse > 0
    assert report.ridge_linear.rmse > 0
    assert report.beats_dummy_on_rmse is True
