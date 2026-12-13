from pathlib import Path

import geopandas as gpd
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from sc401_pipeline.adapters.postgis_repo import replace_geodataframe, upsert_tabular


def normalize_to_srid(
    gdf: gpd.GeoDataFrame,
    target_srid: int = 31982,
    fallback_epsg: int = 4326,
) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        gdf = gdf.set_crs(epsg=fallback_epsg)
    cleaned = gdf[gdf.geometry.notna() & gdf.geometry.is_valid].copy()
    return cleaned.to_crs(epsg=target_srid)


def compute_area_km2(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    result = gdf.copy()
    result["area_km2"] = (result.geometry.area / 1_000_000.0).round(6)
    return result


def prepare_census_tracts(
    gdf: gpd.GeoDataFrame,
    municipality_code: str = "4205407",
    target_srid: int = 31982,
) -> gpd.GeoDataFrame:
    projected = compute_area_km2(normalize_to_srid(gdf, target_srid=target_srid))
    col_map = {c.lower(): c for c in projected.columns}

    cd_setor_col = col_map.get("cd_setor") or col_map.get("cd_geocodi")
    if not cd_setor_col:
        raise KeyError("Coluna de código de setor censitário (CD_SETOR) não encontrada.")

    nm_bairro_col = col_map.get("nm_bairro") or col_map.get("nm_subdist")
    pop_col = col_map.get("pop_total") or col_map.get("v0001")
    dom_col = col_map.get("dom_part_ocup") or col_map.get("v0002")

    out = gpd.GeoDataFrame(
        {
            "cd_setor": projected[cd_setor_col].astype(str),
            "cd_mun": municipality_code,
            "nm_bairro": projected[nm_bairro_col].astype(str) if nm_bairro_col else None,
            "pop_total": pd.to_numeric(projected[pop_col], errors="coerce").astype("Int64") if pop_col else None,
            "dom_part_ocup": pd.to_numeric(projected[dom_col], errors="coerce").astype("Int64") if dom_col else None,
            "area_km2": projected["area_km2"],
        },
        geometry=projected.geometry.make_valid() if hasattr(projected.geometry, "make_valid") else projected.geometry,
        crs=f"EPSG:{target_srid}",
    )
    return out


def prepare_transit_stops(
    gdf: gpd.GeoDataFrame,
    feed_version: str,
    target_srid: int = 31982,
) -> gpd.GeoDataFrame:
    projected = normalize_to_srid(gdf, target_srid=target_srid, fallback_epsg=4326)
    col_map = {c.lower(): c for c in projected.columns}
    stop_id_col = col_map.get("stop_id")
    if not stop_id_col:
        raise KeyError("Coluna 'stop_id' não encontrada nas paradas GTFS.")

    stop_name_col = col_map.get("stop_name")
    trips_col = col_map.get("scheduled_trips_weekday")

    prepared = gpd.GeoDataFrame(
        {
            "stop_id": projected[stop_id_col].astype(str),
            "stop_name": projected[stop_name_col].astype(str) if stop_name_col else None,
            "feed_version": feed_version,
            "scheduled_trips_weekday": (
                pd.to_numeric(projected[trips_col], errors="coerce").round(2)
                if trips_col
                else pd.Series(pd.NA, index=projected.index, dtype="Float64")
            ),
        },
        geometry=projected.geometry,
        crs=f"EPSG:{target_srid}",
    )
    return prepared.rename_geometry("geom")


def prepare_sc401_corridor_zones(
    gdf: gpd.GeoDataFrame,
    target_srid: int = 31982,
) -> gpd.GeoDataFrame:
    """Prepare municipal SC-401 right-of-way polygons, not a road centerline."""
    required = {"id", "via_trecho"}
    missing = required.difference(gdf.columns)
    if missing:
        raise KeyError(f"Colunas obrigatórias ausentes na camada GeoPortal: {sorted(missing)}")

    projected = normalize_to_srid(gdf, target_srid=target_srid)
    codes = projected["via_trecho"].astype(str)
    projected = projected[codes.str.startswith("TR-SC-401")].copy()
    if projected.empty:
        raise ValueError("A camada não contém feições com via_trecho iniciado por 'TR-SC-401'.")

    prepared = gpd.GeoDataFrame(
        {
            "source_feature_id": projected["id"].astype(str),
            "source_code": projected["via_trecho"].astype(str),
            "zone_name": projected["via_trecho"].astype(str) + " — " + projected["id"].astype(str),
            "corridor_role": "faixa_viaria_hierarquizada",
        },
        geometry=projected.geometry,
        crs=f"EPSG:{target_srid}",
    )
    return prepared.rename_geometry("geom")


def prepare_ti_employment_series(
    df: pd.DataFrame,
    source_type: str,
    municipality_code: str = "4205407",
    is_identified: bool = False,
) -> pd.DataFrame:
    required = ["ref_period", "cnae_subclasse"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"Colunas obrigatórias ausentes na série de TI: {missing}")

    clean = df.copy()
    clean["source_type"] = source_type
    clean["cd_mun"] = clean["cd_mun"].astype(str) if "cd_mun" in clean.columns else municipality_code
    clean["ref_period"] = clean["ref_period"].astype(str)
    clean["cnae_subclasse"] = clean["cnae_subclasse"].astype(str)

    for num_col in ["active_links", "admissions", "separations"]:
        if num_col in clean.columns:
            clean[num_col] = pd.to_numeric(clean[num_col], errors="coerce").astype("Int64")
        else:
            clean[num_col] = pd.NA

    if "avg_wage_brl" in clean.columns:
        clean["avg_wage_brl"] = pd.to_numeric(clean["avg_wage_brl"], errors="coerce").round(2)
    else:
        clean["avg_wage_brl"] = None

    clean["is_identified"] = bool(is_identified)
    cols = [
        "source_type",
        "cd_mun",
        "ref_period",
        "cnae_subclasse",
        "active_links",
        "admissions",
        "separations",
        "avg_wage_brl",
        "is_identified",
    ]
    return clean[cols].drop_duplicates(subset=["source_type", "cd_mun", "ref_period", "cnae_subclasse"])


def consolidate_accessibility_summary(engine: Engine, sql_file_path: Path) -> None:
    sql_script = sql_file_path.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(sql_script))


def persist_geo_core_layers(
    engine: Engine,
    tracts_gdf: gpd.GeoDataFrame | None = None,
    corridor_gdf: gpd.GeoDataFrame | None = None,
    stops_gdf: gpd.GeoDataFrame | None = None,
    ti_df: pd.DataFrame | None = None,
) -> None:
    if tracts_gdf is not None and not tracts_gdf.empty:
        replace_geodataframe(
            engine, tracts_gdf, schema="geo_core", table_name="census_tracts_2022",
            dependent_tables=("analytics_eda.tract_accessibility_summary",),
        )
    if corridor_gdf is not None and not corridor_gdf.empty:
        replace_geodataframe(engine, corridor_gdf, schema="geo_core", table_name="sc401_corridor_zones")
    if stops_gdf is not None and not stops_gdf.empty:
        versions = stops_gdf["feed_version"].dropna().astype(str).unique()
        if len(versions) != 1:
            raise ValueError("Cada carga deve conter exatamente uma feed_version GTFS.")
        replace_geodataframe(
            engine, stops_gdf, schema="geo_core", table_name="transit_stops_gtfs",
            key_column="feed_version", key_value=versions[0],
        )
        with engine.begin() as conn:
            conn.execute(text("UPDATE geo_core.gtfs_feed_versions SET is_active = FALSE WHERE is_active"))
            conn.execute(
                text("""
                    INSERT INTO geo_core.gtfs_feed_versions (feed_version, is_active, loaded_at)
                    VALUES (:feed_version, TRUE, NOW())
                    ON CONFLICT (feed_version) DO UPDATE SET is_active = TRUE, loaded_at = NOW()
                """),
                {"feed_version": versions[0]},
            )
    if ti_df is not None and not ti_df.empty:
        upsert_tabular(engine, ti_df, schema="geo_core", table_name="ti_employment_series")
