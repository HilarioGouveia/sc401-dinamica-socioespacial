from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine


@dataclass(frozen=True)
class MoranGlobalResult:
    variable: str
    n_observations: int
    moran_i: float
    expected_i: float
    variance_i: float
    z_score: float
    p_value_approx: float
    interpretation: str


def build_queen_weights(gdf: gpd.GeoDataFrame) -> tuple[list[list[int]], list[list[float]]]:
    """Constrói matriz de vizinhança Queen (contiguity por vértice/aresta) e pesos padronizados por linha."""
    geoms = list(gdf.geometry)
    n = len(geoms)
    neighbors: list[list[int]] = [[] for _ in range(n)]
    weights: list[list[float]] = [[] for _ in range(n)]

    valid_positions = [i for i, geom in enumerate(geoms) if geom is not None and not geom.is_empty]
    if valid_positions:
        valid = gdf.iloc[valid_positions]
        pairs = valid.sindex.query(valid.geometry, predicate="intersects")
        for src, dst in zip(pairs[0].tolist(), pairs[1].tolist()):
            if src == dst:
                continue
            i, j = valid_positions[src], valid_positions[dst]
            neighbors[i].append(j)
        for i, adj in enumerate(neighbors):
            if adj:
                weight = 1.0 / len(adj)
                weights[i] = [weight] * len(adj)

    return neighbors, weights


def spatial_lag(values: np.ndarray, neighbors: list[list[int]], weights: list[list[float]]) -> np.ndarray:
    """Calcula a defasagem espacial (W * z) para cada observação."""
    lag = np.zeros(len(values), dtype=float)
    for i, (nbrs, wts) in enumerate(zip(neighbors, weights)):
        if nbrs and wts:
            lag[i] = float(np.dot(wts, values[nbrs]))
    return lag


def compute_global_moran(gdf: gpd.GeoDataFrame, column: str) -> MoranGlobalResult:
    """Calcula o I de Moran Global (estatística de associação espacial, sem inferência causal)."""
    valid = gdf[[column, "geometry"]].dropna(subset=[column, "geometry"]).reset_index(drop=True)
    y = valid[column].to_numpy(dtype=float)
    n = len(y)
    if n < 3:
        raise ValueError(f"Número insuficiente de observações válidas ({n}) para calcular I de Moran em '{column}'.")

    neighbors, weights = build_queen_weights(valid)
    s0 = sum(sum(w) for w in weights)
    if s0 == 0.0:
        raise ValueError(f"Matriz de pesos espaciais sem conexões (S0=0) para '{column}'.")

    y_mean = float(np.mean(y))
    z = y - y_mean
    wz = spatial_lag(z, neighbors, weights)

    denom = float(np.sum(z ** 2))
    if denom == 0.0:
        raise ValueError(f"Variância nula na variável '{column}'; I de Moran indefinido.")

    moran_i = float((n / s0) * (np.dot(z, wz) / denom))
    expected_i = float(-1.0 / (n - 1))

    # Cálculo de S1 e S2 sob hipótese de normalidade
    s1 = 0.0
    s2 = 0.0
    w_matrix = np.zeros((n, n), dtype=float)
    for i, (nbrs, wts) in enumerate(zip(neighbors, weights)):
        for j, w in zip(nbrs, wts):
            w_matrix[i, j] = w

    for i in range(n):
        for j in range(n):
            wij = w_matrix[i, j]
            wji = w_matrix[j, i]
            s1 += 0.5 * ((wij + wji) ** 2)
        row_sum = float(np.sum(w_matrix[i, :]))
        col_sum = float(np.sum(w_matrix[:, i]))
        s2 += (row_sum + col_sum) ** 2

    a = (n ** 2) * s1 - n * s2 + 3.0 * (s0 ** 2)
    b = (n ** 2 - 1.0) * (s0 ** 2)
    variance_i = float(max(a / b - expected_i ** 2, 1e-12))
    z_score = float((moran_i - expected_i) / np.sqrt(variance_i))

    # Aproximação bilateral via função erro complementar (sem dependência de SciPy)
    from math import erf, sqrt
    p_two_tailed = float(max(0.0, min(1.0, 1.0 - erf(abs(z_score) / sqrt(2.0)))))

    if moran_i > expected_i + 0.02:
        interp = "Autocorrelação espacial positiva (clusters de valores semelhantes)"
    elif moran_i < expected_i - 0.02:
        interp = "Autocorrelação espacial negativa (dispersão / contrastes locais)"
    else:
        interp = "Padrão espacial próximo à aleatoriedade"

    return MoranGlobalResult(
        variable=column,
        n_observations=n,
        moran_i=round(moran_i, 4),
        expected_i=round(expected_i, 4),
        variance_i=round(variance_i, 6),
        z_score=round(z_score, 3),
        p_value_approx=round(p_two_tailed, 4),
        interpretation=interp,
    )


def compute_local_moran_lisa(gdf: gpd.GeoDataFrame, column: str) -> gpd.GeoDataFrame:
    """Calcula indicadores locais (LISA: Ii e quadrante HH/LL/HL/LH) para exploração espacial."""
    out = gdf.copy().reset_index(drop=True)
    y = pd.to_numeric(out[column], errors="coerce").to_numpy(dtype=float)
    neighbors, weights = build_queen_weights(out)

    mean_y = float(np.nanmean(y))
    std_y = float(np.nanstd(y, ddof=0))
    if std_y == 0.0:
        std_y = 1.0

    z = (y - mean_y) / std_y
    wz = spatial_lag(z, neighbors, weights)
    local_i = z * wz

    quadrants: list[str] = []
    for zi, wzi in zip(z, wz):
        if np.isnan(zi) or np.isnan(wzi):
            quadrants.append("NA")
        elif zi >= 0 and wzi >= 0:
            quadrants.append("HH")
        elif zi < 0 and wzi < 0:
            quadrants.append("LL")
        elif zi >= 0 and wzi < 0:
            quadrants.append("HL")
        else:
            quadrants.append("LH")

    out["z_score_var"] = np.round(z, 4)
    out["spatial_lag_var"] = np.round(wz, 4)
    out["lisa_i"] = np.round(local_i, 4)
    out["lisa_quadrant"] = quadrants
    return out


def summarize_by_bairro(df: pd.DataFrame) -> pd.DataFrame:
    """Gera estatísticas descritivas consolidadas por bairro."""
    work = df.copy()
    work["nm_bairro"] = work["nm_bairro"].fillna("Não informado").astype(str)
    grouped = work.groupby("nm_bairro", as_index=False).agg(
        qtd_setores=("cd_setor", "count"),
        pop_total_soma=("pop_total", "sum"),
        dist_sc401_media_m=("dist_sc401_m", "mean"),
        dist_sc401_mediana_m=("dist_sc401_m", "median"),
        paradas_500m_soma=("stops_within_500m", lambda values: values.sum(min_count=1)),
        viagens_programadas_500m_soma=("trips_within_500m", lambda values: values.sum(min_count=1)),
        densidade_media_hab_km2=("pop_density_km2", "mean"),
    )
    for col in ["dist_sc401_media_m", "dist_sc401_mediana_m", "densidade_media_hab_km2"]:
        grouped[col] = grouped[col].round(2)
    return grouped.sort_values("dist_sc401_media_m", na_position="last").reset_index(drop=True)


def summarize_by_buffer_band(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega setores em faixas de distância (buffer) ao eixo da SC-401."""
    work = df.copy()
    bins = [-np.inf, 500.0, 1000.0, 2000.0, np.inf]
    labels = [
        "01. Até 500 m",
        "02. 501 m a 1.000 m",
        "03. 1.001 m a 2.000 m",
        "04. Acima de 2.000 m",
    ]
    work["faixa_distancia_sc401"] = pd.cut(
        pd.to_numeric(work["dist_sc401_m"], errors="coerce"),
        bins=bins,
        labels=labels,
    ).astype(object).fillna("Sem distância calculada")

    grouped = work.groupby("faixa_distancia_sc401", as_index=False).agg(
        qtd_setores=("cd_setor", "count"),
        pop_total_soma=("pop_total", "sum"),
        dist_media_m=("dist_sc401_m", "mean"),
        paradas_500m_media=("stops_within_500m", "mean"),
        viagens_programadas_500m_soma=("trips_within_500m", lambda values: values.sum(min_count=1)),
        densidade_media_hab_km2=("pop_density_km2", "mean"),
    )
    for col in ["dist_media_m", "paradas_500m_media", "densidade_media_hab_km2"]:
        grouped[col] = grouped[col].round(2)
    return grouped.sort_values("faixa_distancia_sc401").reset_index(drop=True)


def load_tracts_eda_from_postgis(engine: Engine, target_srid: int = 31982) -> gpd.GeoDataFrame:
    """Carrega setores censitários e indicadores consolidados em EPSG:31982."""
    sql = text(
        """
        SELECT
            c.cd_setor,
            c.cd_mun,
            c.nm_bairro,
            c.pop_total,
            c.dom_part_ocup,
            c.area_km2,
            a.dist_sc401_m,
            a.stops_within_500m,
            a.trips_within_500m,
            a.pop_density_km2,
            c.geom
        FROM geo_core.census_tracts_2022 c
        LEFT JOIN analytics_eda.tract_accessibility_summary a
            ON a.cd_setor = c.cd_setor
        """
    )
    gdf = gpd.read_postgis(sql, engine, geom_col="geom", crs=f"EPSG:{target_srid}")
    return gdf


def export_eda_artifacts(
    gdf: gpd.GeoDataFrame,
    variables: list[str],
    output_dir: Path,
) -> dict[str, Any]:
    """Gera tabelas descritivas (CSV) e resumo de autocorrelação espacial (JSON)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    bairro_df = summarize_by_bairro(gdf)
    buffer_df = summarize_by_buffer_band(gdf)

    bairro_csv = output_dir / "eda_resumo_bairro.csv"
    buffer_csv = output_dir / "eda_resumo_buffer_sc401.csv"
    bairro_df.to_csv(bairro_csv, index=False)
    buffer_df.to_csv(buffer_csv, index=False)

    moran_results: list[dict[str, Any]] = []
    skipped_variables: dict[str, str] = {}
    lisa_frames: list[pd.DataFrame] = []

    for var in variables:
        if var not in gdf.columns:
            continue
        if pd.to_numeric(gdf[var], errors="coerce").notna().sum() < 3:
            skipped_variables[var] = "Menos de três observações disponíveis."
            continue
        try:
            res = compute_global_moran(gdf, var)
        except ValueError as exc:
            skipped_variables[var] = str(exc)
            continue
        moran_results.append(res.__dict__)
        lisa_df = compute_local_moran_lisa(gdf, var)[
            ["cd_setor", "nm_bairro", "z_score_var", "spatial_lag_var", "lisa_i", "lisa_quadrant"]
        ].copy()
        lisa_df["variable"] = var
        lisa_frames.append(lisa_df)

    lisa_csv = output_dir / "eda_lisa_setores.csv"
    if lisa_frames:
        pd.concat(lisa_frames, ignore_index=True).to_csv(lisa_csv, index=False)

    summary_json = output_dir / "eda_moran_global.json"
    payload = {
        "methodological_note": (
            "Análise exploratória espacial (AEDE) descritiva em EPSG:31982; "
            "não estabelece inferência causal nem substitui auditoria de escala (MAUP)."
        ),
        "global_moran": moran_results,
        "skipped_variables": skipped_variables,
    }
    summary_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "bairro_csv": str(bairro_csv),
        "buffer_csv": str(buffer_csv),
        "lisa_csv": str(lisa_csv),
        "moran_json": str(summary_json),
    }
