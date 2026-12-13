from pathlib import Path
from zipfile import ZipFile

import pandas as pd

from sc401_pipeline.use_cases.audit_sources import audit_file


def test_audit_csv_sample(tmp_path: Path) -> None:
    sample_csv = tmp_path / "amostra_cnae.csv"
    pd.DataFrame({"cd_mun": ["4205407", "4205407"], "cnae": ["6201101", None]}).to_csv(
        sample_csv, sep=";", index=False
    )
    report = audit_file(source_name="mte_amostra", file_path=sample_csv, audit_dir=tmp_path / "audit")
    assert report.row_count == 2
    assert report.null_ratios["cnae"] == 0.5


def test_audit_gtfs_zip_uses_stops_and_checks_required_files(tmp_path: Path) -> None:
    archive_path = tmp_path / "feed.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("feed/stops.txt", "stop_id,stop_name\nS1,Terminal\n")
    report = audit_file("gtfs", archive_path, tmp_path / "audit")
    assert report.row_count == 1
    assert any("trips.txt" in warning for warning in report.warnings)
