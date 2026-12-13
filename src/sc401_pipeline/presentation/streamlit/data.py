from __future__ import annotations

import geopandas as gpd
import pandas as pd
from sqlalchemy import create_engine, text


def load_dashboard_data(database_url: str) -> tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame]:
    """Read dashboard sources from PostGIS without substituting synthetic data."""
    engine = create_engine(database_url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as conn:
            tracts = gpd.read_postgis(
                text("""
                    SELECT c.cd_setor, c.cd_mun, COALESCE(c.nm_bairro, 'Não informado') AS nm_bairro,
                           c.pop_total, c.dom_part_ocup, c.area_km2,
                           a.dist_sc401_m, a.stops_within_500m, a.trips_within_500m,
                           a.pop_density_km2, c.geom
                    FROM geo_core.census_tracts_2022 c
                    LEFT JOIN analytics_eda.tract_accessibility_summary a USING (cd_setor)
                """), conn, geom_col="geom", crs="EPSG:31982")
            tracts = tracts.rename_geometry("geometry")
            manifest = pd.read_sql(text("""
                SELECT source_name AS fonte, file_name AS camada_tabela, vintage AS safra_vintage,
                       record_count AS registros, LEFT(sha256_hash, 10) || '...' AS sha256_prefix,
                       ingested_at, notes AS observacao
                FROM raw_data.ingestion_manifest ORDER BY batch_id DESC
            """), conn)
            ti = pd.read_sql(text("""
                SELECT ref_period, cnae_subclasse, active_links, admissions, separations,
                       admissions - separations AS saldo_liquido, avg_wage_brl, is_identified
                FROM geo_core.ti_employment_series ORDER BY ref_period, cnae_subclasse
            """), conn)
        points = tracts.geometry.representative_point().to_crs(4326)
        tracts["lat"] = points.y
        tracts["lon"] = points.x
        for column in ["pop_total", "area_km2", "pop_density_km2", "dist_sc401_m", "stops_within_500m", "trips_within_500m"]:
            tracts[column] = pd.to_numeric(tracts[column], errors="coerce")
        return tracts, manifest, ti
    finally:
        engine.dispose()
