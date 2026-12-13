import geopandas as gpd
import pandas as pd
from shapely.geometry import Polygon
from sc401_pipeline.use_cases.build_geo_core import (
    prepare_census_tracts,
    prepare_sc401_corridor_zones,
    prepare_ti_employment_series,
)


def test_prepare_census_tracts_and_ti() -> None:
    poly = Polygon([
        (-48.505, -27.550),
        (-48.498, -27.550),
        (-48.498, -27.543),
        (-48.505, -27.543),
    ])
    gdf = gpd.GeoDataFrame(
        {
            "CD_SETOR": ["420540705000001"],
            "NM_BAIRRO": ["Saco Grande"],
            "POP_TOTAL": [850],
            "DOM_PART_OCUP": [310],
        },
        geometry=[poly],
        crs="EPSG:4326",
    )
    prepared = prepare_census_tracts(gdf, municipality_code="4205407", target_srid=31982)
    assert prepared.crs.to_epsg() == 31982
    assert prepared["area_km2"].iloc[0] > 0
    assert prepared["pop_total"].iloc[0] == 850

    ti_raw = pd.DataFrame(
        {
            "ref_period": ["2026-08", "2026-08"],
            "cnae_subclasse": ["6201-1", "6201-1"],
            "active_links": [1200, 1200],
            "admissions": [45, 45],
            "separations": [30, 30],
            "avg_wage_brl": [7500.5, 7500.5],
        }
    )
    ti_clean = prepare_ti_employment_series(ti_raw, source_type="NOVO_CAGED", is_identified=False)
    assert len(ti_clean) == 1
    assert bool(ti_clean["is_identified"].iloc[0]) is False


def test_prepare_sc401_corridor_zones_filters_source_and_projects() -> None:
    from shapely.geometry import Polygon

    polygon = Polygon([
        (-48.50, -27.50),
        (-48.49, -27.50),
        (-48.49, -27.49),
        (-48.50, -27.49),
    ])
    raw = gpd.GeoDataFrame(
        {
            "id": [148, 149],
            "via_trecho": ["TR-SC-401(1)", "TR-SC-403(1)"],
        },
        geometry=[polygon, polygon],
        crs="EPSG:4326",
    )

    prepared = prepare_sc401_corridor_zones(raw, target_srid=31982)

    assert len(prepared) == 1
    assert prepared.crs.to_epsg() == 31982
    assert prepared.geometry.name == "geom"
    assert prepared.iloc[0]["source_feature_id"] == "148"
    assert prepared.iloc[0]["source_code"] == "TR-SC-401(1)"
    assert prepared.iloc[0]["corridor_role"] == "faixa_viaria_hierarquizada"
