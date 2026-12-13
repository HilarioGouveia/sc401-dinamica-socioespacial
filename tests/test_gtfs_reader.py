from pathlib import Path

import pandas as pd

from sc401_pipeline.adapters.gtfs_reader import load_gtfs_stops


def test_load_gtfs_calculates_average_weekday_trips(tmp_path: Path) -> None:
    pd.DataFrame([{"stop_id": "S1", "stop_name": "Central", "stop_lat": -27.5, "stop_lon": -48.5}]).to_csv(tmp_path / "stops.txt", index=False)
    pd.DataFrame([{"route_id": "R1", "service_id": "WEEK", "trip_id": "T1"}]).to_csv(tmp_path / "trips.txt", index=False)
    pd.DataFrame([{"trip_id": "T1", "stop_id": "S1", "stop_sequence": 1}]).to_csv(tmp_path / "stop_times.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1, "friday": 1, "saturday": 0, "sunday": 0, "start_date": "20250101", "end_date": "20250107"}]).to_csv(tmp_path / "calendar.txt", index=False)

    stops = load_gtfs_stops(tmp_path, "feed-2025-01")

    assert stops.loc[0, "scheduled_trips_weekday"] == 1.0
    assert stops.loc[0, "feed_version"] == "feed-2025-01"


def test_load_gtfs_applies_weekday_exceptions(tmp_path: Path) -> None:
    pd.DataFrame([{"stop_id": "S1", "stop_lat": -27.5, "stop_lon": -48.5}]).to_csv(tmp_path / "stops.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "trip_id": "T1"}]).to_csv(tmp_path / "trips.txt", index=False)
    pd.DataFrame([{"trip_id": "T1", "stop_id": "S1"}]).to_csv(tmp_path / "stop_times.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1, "friday": 1, "saturday": 0, "sunday": 0, "start_date": "20250106", "end_date": "20250110"}]).to_csv(tmp_path / "calendar.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "date": "20250108", "exception_type": 2}]).to_csv(tmp_path / "calendar_dates.txt", index=False)

    stops = load_gtfs_stops(tmp_path, "feed-exception")

    assert stops.loc[0, "scheduled_trips_weekday"] == 0.8


def test_load_gtfs_expands_frequency_based_trips(tmp_path: Path) -> None:
    pd.DataFrame([{"stop_id": "S1", "stop_lat": -27.5, "stop_lon": -48.5}]).to_csv(tmp_path / "stops.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "trip_id": "T1"}]).to_csv(tmp_path / "trips.txt", index=False)
    pd.DataFrame([{"trip_id": "T1", "stop_id": "S1"}]).to_csv(tmp_path / "stop_times.txt", index=False)
    pd.DataFrame([{"service_id": "WEEK", "monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1, "friday": 1, "saturday": 0, "sunday": 0, "start_date": "20250106", "end_date": "20250110"}]).to_csv(tmp_path / "calendar.txt", index=False)
    pd.DataFrame([{"trip_id": "T1", "start_time": "06:00:00", "end_time": "08:00:00", "headway_secs": 3600, "exact_times": 1}]).to_csv(tmp_path / "frequencies.txt", index=False)

    stops = load_gtfs_stops(tmp_path, "feed-frequency")

    assert stops.loc[0, "scheduled_trips_weekday"] == 2.0
