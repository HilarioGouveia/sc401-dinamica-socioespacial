from __future__ import annotations

from datetime import date, timedelta
from math import ceil
from pathlib import Path

import geopandas as gpd
import pandas as pd


def _gtfs_date(value: object) -> date:
    return pd.to_datetime(str(value), format="%Y%m%d", errors="raise").date()


def _weekday_counts(gtfs_dir: Path) -> tuple[dict[str, int], int]:
    """Return active Mon–Fri dates per service and weekday dates in the feed span."""
    calendar_path = gtfs_dir / "calendar.txt"
    exceptions_path = gtfs_dir / "calendar_dates.txt"
    calendar = pd.read_csv(calendar_path, dtype=str) if calendar_path.exists() else pd.DataFrame()
    exceptions = pd.read_csv(exceptions_path, dtype=str) if exceptions_path.exists() else pd.DataFrame()
    if calendar.empty and exceptions.empty:
        raise ValueError("GTFS precisa conter calendar.txt ou calendar_dates.txt.")

    starts: list[date] = []
    ends: list[date] = []
    if not calendar.empty:
        starts.extend(_gtfs_date(value) for value in calendar["start_date"])
        ends.extend(_gtfs_date(value) for value in calendar["end_date"])
    if not exceptions.empty:
        starts.extend(_gtfs_date(value) for value in exceptions["date"])
        ends.extend(_gtfs_date(value) for value in exceptions["date"])
    start, end = min(starts), max(ends)
    weekday_dates = [start + timedelta(days=i) for i in range((end - start).days + 1)
                     if (start + timedelta(days=i)).weekday() < 5]
    denominator = len(weekday_dates)
    active: dict[str, int] = {}

    if not calendar.empty:
        weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday"]
        for row in calendar.to_dict("records"):
            service_start, service_end = _gtfs_date(row["start_date"]), _gtfs_date(row["end_date"])
            count = sum(
                1 for current in weekday_dates
                if service_start <= current <= service_end and row[weekdays[current.weekday()]] == "1"
            )
            active[str(row["service_id"])] = count

    if not exceptions.empty:
        for row in exceptions.to_dict("records"):
            current = _gtfs_date(row["date"])
            if current.weekday() >= 5:
                continue
            service_id = str(row["service_id"])
            # exception_type=1 adds service, 2 removes service for the date.
            active[service_id] = active.get(service_id, 0) + (1 if row["exception_type"] == "1" else -1)

    return {key: max(value, 0) for key, value in active.items()}, denominator


def _frequency_trip_counts(gtfs_dir: Path) -> dict[str, int]:
    frequency_path = gtfs_dir / "frequencies.txt"
    if not frequency_path.exists():
        return {}
    frequencies = pd.read_csv(frequency_path, dtype=str)

    def seconds(value: str) -> int:
        hours, minutes, secs = (int(part) for part in value.split(":"))
        return hours * 3600 + minutes * 60 + secs

    frequencies["departure_count"] = frequencies.apply(
        lambda row: ceil((seconds(row["end_time"]) - seconds(row["start_time"])) / int(row["headway_secs"])),
        axis=1,
    )
    return frequencies.groupby("trip_id")["departure_count"].sum().astype(int).to_dict()


def load_gtfs_stops(gtfs_dir: Path, feed_version: str) -> gpd.GeoDataFrame:
    """Load GTFS stops and estimate mean weekday trips serving each stop.

    The estimate counts distinct trip/stop pairs, weighted by the number of
    active weekdays for each service over the feed's calendar span.
    """
    stops_path, trips_path, times_path = (gtfs_dir / name for name in ("stops.txt", "trips.txt", "stop_times.txt"))
    missing = [path.name for path in (stops_path, trips_path, times_path) if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Arquivos GTFS obrigatórios ausentes: {', '.join(missing)}")

    stops = pd.read_csv(stops_path, dtype={"stop_id": str, "stop_name": str})
    trips = pd.read_csv(trips_path, dtype={"trip_id": str, "service_id": str}, usecols=["trip_id", "service_id"])
    stop_times = pd.read_csv(times_path, dtype={"trip_id": str, "stop_id": str}, usecols=["trip_id", "stop_id"])
    service_weekdays, total_weekdays = _weekday_counts(gtfs_dir)
    if total_weekdays == 0:
        raise ValueError("O período do feed não contém dias úteis.")

    frequency_counts = _frequency_trip_counts(gtfs_dir)
    trip_days = trips.assign(
        active_weekdays=trips["service_id"].map(service_weekdays).fillna(0),
        trips_per_service_day=trips["trip_id"].map(frequency_counts).fillna(1),
    )
    stop_trip = stop_times[["stop_id", "trip_id"]].drop_duplicates().merge(
        trip_days[["trip_id", "active_weekdays", "trips_per_service_day"]], on="trip_id", how="left"
    )
    stop_trip["scheduled_weekday_total"] = stop_trip["active_weekdays"] * stop_trip["trips_per_service_day"]
    trips_by_stop = (
        stop_trip.groupby("stop_id", as_index=False)["scheduled_weekday_total"].sum()
        .assign(scheduled_trips_weekday=lambda frame: (frame["scheduled_weekday_total"] / total_weekdays).round(2))
        [["stop_id", "scheduled_trips_weekday"]]
    )
    stops = stops.merge(trips_by_stop, on="stop_id", how="left")
    stops["scheduled_trips_weekday"] = stops["scheduled_trips_weekday"].fillna(0.0).astype(float)
    gdf = gpd.GeoDataFrame(
        stops,
        geometry=gpd.points_from_xy(stops["stop_lon"], stops["stop_lat"]),
        crs="EPSG:4326",
    )
    gdf["feed_version"] = feed_version
    return gdf
