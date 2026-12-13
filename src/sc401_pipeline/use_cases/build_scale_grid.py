from __future__ import annotations

import math
from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from sqlalchemy import text
from sqlalchemy.engine import Engine

DEFAULT_MAUP_NOTE = (
    "Redistribuição espacial por fração de área em EPSG:31982 (hipótese de uniformidade "
    "dentro do setor censitário). Sujeita ao Modifiable Areal Unit Problem (MAUP) e à "
    "incerteza de escala; não representa contagem direta nem inferência causal."
)


@dataclass(frozen=True)
class ScaleComparisonSummary:
    cell_size_m: float
    n_tracts_input: int
    n_cells_generated: int
    n_overlaps: int
    total_pop_input: float
    total_pop_allocated: float
    total_trips_input: float | None
    total_trips_allocated: float | None
    maup_note: str


def generate_regular_grid(
    gdf: gpd.GeoDataFrame,
    cell_size_m: float = 500.0,
    target_srid: int = 31982,
) -> gpd.GeoDataFrame:
    """Gera grade retangular regular em EPSG:31982 cobrindo o bounding box das geometrias."""
    if cell_size_m <= 0:
        raise ValueError("cell_size_m deve ser maior que zero.")
    if gdf.empty:
        return gpd.GeoDataFrame({"cell_id": [], "cell_size_m": []}, geometry=[], crs=f"EPSG:{target_srid}")

    projected = gdf.to_crs(epsg=target_srid) if gdf.crs and gdf.crs.to_epsg() != target_srid else gdf.copy()
    valid = projected[projected.geometry.notna() & ~projected.geometry.is_empty].copy()
    if valid.empty:
        return gpd.GeoDataFrame({"cell_id": [], "cell_size_m": []}, geometry=[], crs=f"EPSG:{target_srid}")

    minx, miny, maxx, maxy = valid.total_bounds
    x_start = math.floor(minx / cell_size_m) * cell_size_m
    y_start = math.floor(miny / cell_size_m) * cell_size_m
    x_end = math.ceil(maxx / cell_size_m) * cell_size_m
    y_end = math.ceil(maxy / cell_size_m) * cell_size_m

    xs = np.arange(x_start, x_end, cell_size_m, dtype=float)
    ys = np.arange(y_start, y_end, cell_size_m, dtype=float)

    rows: list[dict] = []
    geoms = []
    for row_idx, y0 in enumerate(ys):
        for col_idx, x0 in enumerate(xs):
            cell_geom = box(x0, y0, x0 + cell_size_m, y0 + cell_size_m)
            # Mantém apenas células que intersectam ao menos uma geometria válida
            if valid.geometry.intersects(cell_geom).any():
                rows.append(
                    {
                        "cell_id": f"G{int(cell_size_m)}_R{row_idx:04d}_C{col_idx:04d}",
                        "cell_size_m": float(cell_size_m),
                    }
                )
                geoms.append(cell_geom)

    return gpd.GeoDataFrame(rows, geometry=geoms, crs=f"EPSG:{target_srid}")


def build_areal_scale_comparison(
    tracts_gdf: gpd.GeoDataFrame,
    cell_size_m: float = 500.0,
    target_srid: int = 31982,
    maup_note: str = DEFAULT_MAUP_NOTE,
) -> tuple[pd.DataFrame, pd.DataFrame, ScaleComparisonSummary]:
    """Calcula redistribuição por fração de área entre setores censitários e grade regular em EPSG:31982."""
    if tracts_gdf.empty:
        empty_pairs = pd.DataFrame(
            columns=[
                "cd_setor",
                "cell_id",
                "cell_size_m",
                "overlap_area_km2",
                "area_weight",
                "allocated_pop",
                "allocated_trips_500m",
                "maup_note",
            ]
        )
        empty_cells = pd.DataFrame(
            columns=["cell_id", "cell_size_m", "pop_redistributed", "trips_500m_redistributed", "n_tracts_touching"]
        )
        summary = ScaleComparisonSummary(
            cell_size_m=float(cell_size_m),
            n_tracts_input=0,
            n_cells_generated=0,
            n_overlaps=0,
            total_pop_input=0.0,
            total_pop_allocated=0.0,
            total_trips_input=0.0,
            total_trips_allocated=0.0,
            maup_note=maup_note,
        )
        return empty_pairs, empty_cells, summary

    work = tracts_gdf.to_crs(epsg=target_srid) if tracts_gdf.crs and tracts_gdf.crs.to_epsg() != target_srid else tracts_gdf.copy()
    work = work[work.geometry.notna() & work.geometry.is_valid & ~work.geometry.is_empty].copy()
    work["cd_setor"] = work["cd_setor"].astype(str)
    work["pop_total_num"] = pd.to_numeric(work.get("pop_total", 0.0), errors="coerce").fillna(0.0)
    if "trips_within_500m" in work:
        work["trips_num"] = pd.to_numeric(work["trips_within_500m"], errors="coerce")
    else:
        work["trips_num"] = np.nan
    work["_tract_area_m2"] = work.geometry.area

    grid_gdf = generate_regular_grid(work, cell_size_m=cell_size_m, target_srid=target_srid)

    left_sub = work[["cd_setor", "pop_total_num", "trips_num", "_tract_area_m2", "geometry"]].copy()
    inter = gpd.overlay(left_sub, grid_gdf, how="intersection", keep_geom_type=False)

    if inter.empty:
        return build_areal_scale_comparison(work.iloc[0:0], cell_size_m=cell_size_m, target_srid=target_srid, maup_note=maup_note)

    inter["_inter_area_m2"] = inter.geometry.area
    inter = inter[inter["_inter_area_m2"] > 0].copy()
    inter["overlap_area_km2"] = (inter["_inter_area_m2"] / 1_000_000.0).round(6)
    inter["area_weight"] = np.where(
        inter["_tract_area_m2"] > 0,
        (inter["_inter_area_m2"] / inter["_tract_area_m2"]).clip(0.0, 1.0),
        0.0,
    ).round(6)
    inter["allocated_pop"] = (inter["pop_total_num"] * inter["area_weight"]).round(4)
    inter["allocated_trips_500m"] = (inter["trips_num"] * inter["area_weight"]).round(4)
    inter["maup_note"] = maup_note

    pairs_df = inter[
        [
            "cd_setor",
            "cell_id",
            "cell_size_m",
            "overlap_area_km2",
            "area_weight",
            "allocated_pop",
            "allocated_trips_500m",
            "maup_note",
        ]
    ].reset_index(drop=True)

    cell_agg_df = (
        pairs_df.groupby(["cell_id", "cell_size_m"], as_index=False)
        .agg(
            pop_redistributed=("allocated_pop", "sum"),
            trips_500m_redistributed=("allocated_trips_500m", lambda values: values.sum(min_count=1)),
            n_tracts_touching=("cd_setor", "nunique"),
        )
        .sort_values("trips_500m_redistributed", ascending=False)
        .reset_index(drop=True)
    )
    cell_agg_df["pop_redistributed"] = cell_agg_df["pop_redistributed"].round(2)
    cell_agg_df["trips_500m_redistributed"] = cell_agg_df["trips_500m_redistributed"].round(2)

    summary = ScaleComparisonSummary(
        cell_size_m=float(cell_size_m),
        n_tracts_input=int(work["cd_setor"].nunique()),
        n_cells_generated=len(grid_gdf),
        n_overlaps=len(pairs_df),
        total_pop_input=round(float(work["pop_total_num"].sum()), 2),
        total_pop_allocated=round(float(pairs_df["allocated_pop"].sum()), 2),
        total_trips_input=(round(float(work["trips_num"].sum()), 2) if work["trips_num"].notna().any() else None),
        total_trips_allocated=(round(float(pairs_df["allocated_trips_500m"].sum()), 2) if pairs_df["allocated_trips_500m"].notna().any() else None),
        maup_note=maup_note,
    )
    return pairs_df, cell_agg_df, summary


def persist_scale_comparison(engine: Engine, pairs_df: pd.DataFrame, cell_size_m: float) -> None:
    """Persiste a comparação de escala para um dado cell_size_m de forma idempotente."""
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM analytics_eda.scale_comparison_grid WHERE cell_size_m = :cell_size_m"),
            {"cell_size_m": float(cell_size_m)},
        )
        if not pairs_df.empty:
            pairs_df.to_sql(
                "scale_comparison_grid",
                conn,
                schema="analytics_eda",
                if_exists="append",
                index=False,
                method="multi",
            )
