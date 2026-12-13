import geopandas as gpd
from shapely.geometry import box

from sc401_pipeline.use_cases.run_spatial_eda import (
    compute_global_moran,
    compute_local_moran_lisa,
    summarize_by_bairro,
    summarize_by_buffer_band,
)


def test_spatial_eda_grid() -> None:
    # Grade 2x2 contígua em EPSG:31982 (cada célula de 500m x 500m)
    cells = [
        box(740000, 6950000, 740500, 6950500),
        box(740500, 6950000, 741000, 6950500),
        box(740000, 6950500, 740500, 6951000),
        box(740500, 6950500, 741000, 6951000),
    ]
    gdf = gpd.GeoDataFrame(
        {
            "cd_setor": ["S1", "S2", "S3", "S4"],
            "nm_bairro": ["Saco Grande", "Saco Grande", "João Paulo", "João Paulo"],
            "pop_total": [500, 480, 120, 100],
            "dist_sc401_m": [200.0, 450.0, 1200.0, 1600.0],
            "stops_within_500m": [4, 3, 1, 0],
            "trips_within_500m": [120, 90, 25, 0],
            "pop_density_km2": [2000.0, 1920.0, 480.0, 400.0],
        },
        geometry=cells,
        crs="EPSG:31982",
    )

    bairro_df = summarize_by_bairro(gdf)
    buffer_df = summarize_by_buffer_band(gdf)
    moran = compute_global_moran(gdf, "pop_density_km2")
    lisa = compute_local_moran_lisa(gdf, "pop_density_km2")

    assert len(bairro_df) == 2
    assert len(buffer_df) == 2
    assert moran.n_observations == 4
    # Queen contiguity connects every square to all three others, so the
    # row-standardized four-cell graph yields the theoretical expectation -1/3.
    assert moran.moran_i == moran.expected_i
    assert set(lisa["lisa_quadrant"]).issubset({"HH", "LL", "HL", "LH"})
