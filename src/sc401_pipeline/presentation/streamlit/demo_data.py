"""Small, deterministic synthetic data for public dashboard demonstrations."""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box


def load_demo_datasets() -> tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(401)
    neighborhoods = [
        "Bairro Demo Norte",
        "Bairro Demo Central",
        "Bairro Demo Leste",
        "Bairro Demo Sul",
        "Bairro Demo Oeste",
        "Bairro Demo Costeiro",
    ]
    tract_rows: list[dict] = []
    polygons = []
    for row in range(6):
        for col in range(10):
            index = row * 10 + col
            population = int(rng.integers(300, 1600))
            area_km2 = 0.25
            distance = round(max(0.0, row * 350 + abs(col - 4.5) * 90 + rng.normal(0, 80)), 1)
            stops = max(0, round(7 - distance / 450 + rng.normal(0, 1.2)))
            trips = round(stops * rng.uniform(18, 42), 2)
            tract_rows.append(
                {
                    "cd_setor": f"DEMO-{index + 1:04d}",
                    "cd_mun": "4205407",
                    "nm_bairro": neighborhoods[(row + col // 2) % len(neighborhoods)],
                    "pop_total": population,
                    "dom_part_ocup": int(population / rng.uniform(2.4, 3.1)),
                    "area_km2": area_km2,
                    "dist_sc401_m": distance,
                    "stops_within_500m": stops,
                    "trips_within_500m": trips,
                    "pop_density_km2": round(population / area_km2, 2),
                }
            )
            x0 = 740_000 + col * 500
            y0 = 6_950_000 + row * 500
            polygons.append(box(x0, y0, x0 + 500, y0 + 500))

    tracts = gpd.GeoDataFrame(tract_rows, geometry=polygons, crs="EPSG:31982")
    representative_points = tracts.geometry.representative_point().to_crs(4326)
    tracts["lat"] = representative_points.y
    tracts["lon"] = representative_points.x

    manifest = pd.DataFrame(
        [
            {
                "fonte": "DEMONSTRAÇÃO — IBGE sintético",
                "camada_tabela": "geo_core.census_tracts_2022 (simulado)",
                "safra_vintage": "DEMO",
                "registros": len(tracts),
                "sha256_prefix": "sintético",
                "ingested_at": pd.NaT,
                "observacao": "Dados artificiais para demonstração; não correspondem a setores reais.",
            },
            {
                "fonte": "DEMONSTRAÇÃO — GTFS sintético",
                "camada_tabela": "geo_core.transit_stops_gtfs (simulado)",
                "safra_vintage": "DEMO",
                "registros": int(sum(row["stops_within_500m"] for row in tract_rows)),
                "sha256_prefix": "sintético",
                "ingested_at": pd.NaT,
                "observacao": "Oferta gerada aleatoriamente; não representa horários ou paradas reais.",
            },
            {
                "fonte": "DEMONSTRAÇÃO — MTE sintético",
                "camada_tabela": "geo_core.ti_employment_series (simulado)",
                "safra_vintage": "DEMO",
                "registros": 128,
                "sha256_prefix": "sintético",
                "ingested_at": pd.NaT,
                "observacao": "Série artificial para demonstrar os gráficos.",
            },
        ]
    )

    periods = pd.date_range("2024-01-01", "2026-08-01", freq="MS").strftime("%Y-%m")
    cnaes = ["6201-1", "6202-0", "6203-8", "6209-1"]
    ti_rows = []
    for period_index, period in enumerate(periods):
        for cnae_index, cnae in enumerate(cnaes):
            admissions = int(75 + cnae_index * 18 + (period_index % 6) * 7)
            separations = int(61 + cnae_index * 15 + (period_index % 5) * 6)
            ti_rows.append(
                {
                    "ref_period": period,
                    "cnae_subclasse": cnae,
                    "active_links": 2400 + cnae_index * 650 + period_index * 22,
                    "admissions": admissions,
                    "separations": separations,
                    "saldo_liquido": admissions - separations,
                    "avg_wage_brl": round(6850 + cnae_index * 540 + period_index * 35, 2),
                    "is_identified": False,
                }
            )
    return tracts, manifest, pd.DataFrame(ti_rows)
