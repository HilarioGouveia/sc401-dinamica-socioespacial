from pathlib import Path

import typer

from sc401_pipeline.adapters.geoportal_client import load_geoportal_layer
from sc401_pipeline.adapters.gtfs_reader import load_gtfs_stops
from sc401_pipeline.adapters.ibge_reader import read_census_tracts
from sc401_pipeline.adapters.mte_reader import filter_ti_cnae, read_mte_table
from sc401_pipeline.adapters.postgis_repo import get_engine
from sc401_pipeline.config import settings
from sc401_pipeline.use_cases.audit_sources import audit_file
from sc401_pipeline.use_cases.build_geo_core import (
    consolidate_accessibility_summary,
    persist_geo_core_layers,
    prepare_census_tracts,
    prepare_sc401_corridor_zones,
    prepare_ti_employment_series,
    prepare_transit_stops,
)
from sc401_pipeline.use_cases.build_scale_grid import (
    build_areal_scale_comparison,
    persist_scale_comparison,
)
from sc401_pipeline.use_cases.ingest_raw import register_raw_file
from sc401_pipeline.use_cases.run_spatial_eda import (
    export_eda_artifacts,
    load_tracts_eda_from_postgis,
)
from sc401_pipeline.use_cases.train_baseline_phase2 import (
    DEFAULT_TARGET,
    export_baseline_report_json,
    persist_baseline_run,
    train_and_evaluate_baseline,
)

app = typer.Typer(help="CLI do projeto SC-401 — Fases 1 e 2 (SDD-SC401-001 / SDD-SC401-002)")


@app.command()
def audit(source_name: str, file_path: Path) -> None:
    """Audita um arquivo de amostra e salva relatório JSON em data/audit."""
    report = audit_file(source_name=source_name, file_path=file_path, audit_dir=settings.data_audit_dir)
    typer.echo(report.model_dump_json(indent=2))


@app.command()
def ingest(
    source_name: str,
    vintage: str,
    file_path: Path,
    record_count: int | None = None,
    notes: str | None = None,
) -> None:
    """Calcula hash SHA-256 do arquivo bruto e registra o lote no PostGIS."""
    record = register_raw_file(
        database_url=settings.database_url,
        source_name=source_name,
        vintage=vintage,
        file_path=file_path,
        record_count=record_count,
        notes=notes,
    )
    typer.echo(record.model_dump_json(indent=2))


@app.command("build-core")
def build_core(
    tracts_path: Path | None = None,
    corridor_path: Path | None = None,
    gtfs_dir: Path | None = None,
    feed_version: str = "gtfs_atual",
    mte_path: Path | None = None,
    source_type: str = "NOVO_CAGED",
    consolidate_sql: Path = Path("sql/04_build_accessibility_summary.sql"),
    skip_consolidation: bool = False,
) -> None:
    """Prepara camadas em EPSG:31982, carrega geo_core e consolida analytics_eda."""
    engine = get_engine(settings.database_url)

    tracts_prepared = None
    if tracts_path is not None:
        raw_tracts = read_census_tracts(tracts_path, municipality_code=settings.municipality_code)
        tracts_prepared = prepare_census_tracts(
            raw_tracts,
            municipality_code=settings.municipality_code,
            target_srid=settings.target_srid,
        )

    corridor_prepared = None
    if corridor_path is not None:
        raw_corridor = load_geoportal_layer(corridor_path)
        corridor_prepared = prepare_sc401_corridor_zones(
            raw_corridor,
            target_srid=settings.target_srid,
        )

    stops_prepared = None
    if gtfs_dir is not None:
        raw_stops = load_gtfs_stops(gtfs_dir, feed_version=feed_version)
        stops_prepared = prepare_transit_stops(raw_stops, feed_version=feed_version, target_srid=settings.target_srid)

    ti_prepared = None
    if mte_path is not None:
        raw_mte = read_mte_table(mte_path)
        ti_filtered = filter_ti_cnae(raw_mte)
        ti_prepared = prepare_ti_employment_series(
            ti_filtered,
            source_type=source_type,
            municipality_code=settings.municipality_code,
            is_identified=False,
        )

    persist_geo_core_layers(
        engine=engine,
        tracts_gdf=tracts_prepared,
        corridor_gdf=corridor_prepared,
        stops_gdf=stops_prepared,
        ti_df=ti_prepared,
    )

    if not skip_consolidation and consolidate_sql.exists():
        consolidate_accessibility_summary(engine=engine, sql_file_path=consolidate_sql)
        typer.echo("Camadas geo_core atualizadas e analytics_eda consolidado.")
    elif skip_consolidation:
        typer.echo("Camadas geo_core atualizadas; consolidação ignorada por opção.")
    else:
        typer.echo("Camadas geo_core atualizadas (SQL de consolidação não encontrado).")


@app.command("run-eda")
def run_eda(
    output_dir: Path = Path("data/audit/eda"),
    variables: str = "dist_sc401_m,stops_within_500m,trips_within_500m,pop_density_km2",
) -> None:
    """Executa AEDE (estatísticas descritivas + Moran Global / LISA) em EPSG:31982."""
    engine = get_engine(settings.database_url)
    gdf = load_tracts_eda_from_postgis(engine, target_srid=settings.target_srid)
    var_list = [v.strip() for v in variables.split(",") if v.strip()]
    paths = export_eda_artifacts(gdf=gdf, variables=var_list, output_dir=output_dir)
    typer.echo(f"Artefatos AEDE exportados: {paths}")


@app.command("build-scale")
def build_scale(
    cell_size_m: float = 500.0,
    persist: bool = True,
    output_csv: Path | None = Path("data/audit/phase2_scale_cells.csv"),
) -> None:
    """Executa comparação de escala (setores vs. grade regular em EPSG:31982 / MAUP)."""
    engine = get_engine(settings.database_url)
    gdf = load_tracts_eda_from_postgis(engine, target_srid=settings.target_srid)
    pairs_df, cell_df, summary = build_areal_scale_comparison(
        tracts_gdf=gdf,
        cell_size_m=cell_size_m,
        target_srid=settings.target_srid,
    )
    if persist:
        persist_scale_comparison(engine=engine, pairs_df=pairs_df, cell_size_m=cell_size_m)
    if output_csv is not None:
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        cell_df.to_csv(output_csv, index=False)
    typer.echo(
        f"Escala {cell_size_m}m concluída | Células: {summary.n_cells_generated} | "
        f"Viagens redistribuídas: {summary.total_trips_allocated if summary.total_trips_allocated is not None else 'desconhecidas (GTFS ausente)'} | MAUP: {summary.maup_note}"
    )


@app.command("train-baseline")
def train_baseline(
    target: str = DEFAULT_TARGET,
    n_blocks: int = 4,
    alpha: float = 1.0,
    persist: bool = True,
    output_json: Path = Path("data/audit/phase2_baseline_report.json"),
) -> None:
    """Treina e avalia o baseline de alvo único com validação em blocos espaciais."""
    engine = get_engine(settings.database_url)
    gdf = load_tracts_eda_from_postgis(engine, target_srid=settings.target_srid)
    report = train_and_evaluate_baseline(
        df=gdf,
        target_variable=target,
        n_blocks=n_blocks,
        ridge_alpha=alpha,
    )
    if persist:
        persist_baseline_run(engine=engine, report=report)
    export_baseline_report_json(report=report, output_path=output_json)
    typer.echo(report.dummy_median)
    typer.echo(report.ridge_linear)
    typer.echo(f"Supera dummy_median em RMSE: {report.beats_dummy_on_rmse}")


if __name__ == "__main__":
    app()
