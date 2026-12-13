import geopandas as gpd
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def get_engine(database_url: str) -> Engine:
    return create_engine(database_url, future=True)


def append_manifest(engine: Engine, record: dict) -> None:
    sql = text(
        """
        INSERT INTO raw_data.ingestion_manifest (
            source_name, vintage, file_name, sha256_hash, record_count, notes
        ) VALUES (
            :source_name, :vintage, :file_name, :sha256_hash, :record_count, :notes
        )
        """
    )
    with engine.begin() as conn:
        conn.execute(sql, record)


def replace_geodataframe(
    engine: Engine,
    gdf: gpd.GeoDataFrame,
    schema: str,
    table_name: str,
    *,
    key_column: str | None = None,
    key_value: str | None = None,
    dependent_tables: tuple[str, ...] = (),
) -> None:
    """Replace table contents while preserving its DDL, indexes and constraints.

    If a key is supplied, only that partition is replaced. Geometry columns are
    normalized to the repository's canonical ``geom`` name.
    """
    if gdf.empty:
        return
    frame = gdf.copy()
    if frame.geometry.name != "geom":
        frame = frame.rename_geometry("geom")
    if key_column and key_column not in frame.columns:
        raise KeyError(f"Coluna de partição ausente: {key_column}")
    if key_column and key_value is None:
        raise ValueError("key_value é obrigatório quando key_column é informado.")

    with engine.begin() as conn:
        for dependent in dependent_tables:
            dependent_schema, dependent_name = dependent.split(".", 1)
            conn.execute(text(f'DELETE FROM "{dependent_schema}"."{dependent_name}"'))
        if key_column:
            conn.execute(
                text(f'DELETE FROM "{schema}"."{table_name}" WHERE "{key_column}" = :key_value'),
                {"key_value": key_value},
            )
        else:
            conn.execute(text(f'DELETE FROM "{schema}"."{table_name}"'))
        frame.to_postgis(name=table_name, con=conn, schema=schema, if_exists="append", index=False)


def upsert_tabular(engine: Engine, df: pd.DataFrame, schema: str, table_name: str) -> None:
    if df.empty:
        return
    # Upsert via PostgreSQL so a reload updates existing business keys.
    temp_table = f"_incoming_{table_name}"
    with engine.begin() as conn:
        df.to_sql(name=temp_table, con=conn, schema=schema, if_exists="replace", index=False)
        if table_name == "ti_employment_series":
            cols = ["source_type", "cd_mun", "ref_period", "cnae_subclasse", "active_links", "admissions", "separations", "avg_wage_brl", "is_identified"]
            update_cols = cols[4:]
            conn.execute(text(f'''
                INSERT INTO {schema}.{table_name} ({", ".join(cols)})
                SELECT {", ".join(cols)} FROM {schema}.{temp_table}
                ON CONFLICT (source_type, cd_mun, ref_period, cnae_subclasse)
                DO UPDATE SET {", ".join(f"{col} = EXCLUDED.{col}" for col in update_cols)}
            '''))
        conn.execute(text(f'DROP TABLE {schema}.{temp_table}'))
