import geopandas as gpd
from shapely.geometry import box
from sc401_pipeline.use_cases.build_scale_grid import (
    build_areal_scale_comparison,
    generate_regular_grid,
)


def test_build_areal_scale_comparison() -> None:
    tracts = gpd.GeoDataFrame(
        {
            "cd_setor": ["4205407001", "4205407002"],
            "pop_total": [1000, 500],
            "trips_within_500m": [200, 100],
        },
        geometry=[
            box(740000, 6950000, 741000, 6951000),
            box(741000, 6950000, 742000, 6951000),
        ],
        crs="EPSG:31982",
    )

    grid = generate_regular_grid(tracts, cell_size_m=500.0, target_srid=31982)
    assert len(grid) == 8
    assert grid.crs.to_epsg() == 31982

    pairs_df, cell_df, summary = build_areal_scale_comparison(tracts, cell_size_m=500.0, target_srid=31982)
    assert not pairs_df.empty
    assert not cell_df.empty
    assert summary.n_tracts_input == 2
    assert abs(summary.total_pop_allocated - summary.total_pop_input) < 1.0
    assert abs(summary.total_trips_allocated - summary.total_trips_input) < 1.0
