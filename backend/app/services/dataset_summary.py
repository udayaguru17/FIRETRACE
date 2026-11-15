
import json
from pathlib import Path

from fastapi import HTTPException

from app.schemas.dataset import (
    DatasetIntegritySummary,
    HistoricalDatasetSummary,
    PlatformDatasetCount,
    YearlyDatasetCount,
)
from app.schemas.observations import SatellitePlatform


PROJECT_ROOT = Path(__file__).resolve().parents[3]

REPORT_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "diagnostics"
    / "historical_parquet_integrity_report.json"
)

PARQUET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)


PLATFORM_MAPPING = {
    "Aqua": SatellitePlatform.MODIS_AQUA,
    "Terra": SatellitePlatform.MODIS_TERRA,
    "Suomi-NPP": SatellitePlatform.VIIRS_SUOMI_NPP,
    "NOAA-20": SatellitePlatform.VIIRS_NOAA_20,
}


def get_historical_dataset_summary() -> HistoricalDatasetSummary:
    """Return the verified summary of the historical global dataset."""

    if not REPORT_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Historical dataset validation report is unavailable.",
        )

    if not PARQUET_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Historical Parquet dataset is unavailable.",
        )

    try:
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))

        total = int(report["rows_scanned"])
        raw_platform_counts = report["platform_counts"]
        raw_sensor_counts = report["sensor_counts"]
        raw_year_counts = report["year_counts"]

        # Ensure all reported categories reconcile to the scanned row total.
        if sum(int(value) for value in raw_platform_counts.values()) != total:
            raise ValueError("Platform counts do not match the total row count.")

        if sum(int(value) for value in raw_sensor_counts.values()) != total:
            raise ValueError("Sensor counts do not match the total row count.")

        if sum(int(value) for value in raw_year_counts.values()) != total:
            raise ValueError("Yearly counts do not match the total row count.")

        platforms = [
            PlatformDatasetCount(
                platform=platform_enum,
                observation_count=int(raw_platform_counts[platform_name]),
            )
            for platform_name, platform_enum in PLATFORM_MAPPING.items()
        ]

        yearly_counts = [
            YearlyDatasetCount(
                year=int(year),
                observation_count=int(count),
            )
            for year, count in sorted(raw_year_counts.items())
        ]

        integrity = DatasetIntegritySummary(
            null_required_values=report["null_required_values"],
            invalid_coordinates=int(report["invalid_coordinates"]),
            invalid_dates=int(report["invalid_dates"]),
            timestamp_mismatches=int(report["timestamp_mismatches"]),
            negative_frp=int(report["negative_frp"]),
            frp_valid_mismatches=int(report["frp_valid_mismatches"]),
        )

        viirs_total = (
            int(raw_sensor_counts["SUOMI_NPP"])
            + int(raw_sensor_counts["NOAA_20"])
        )

        return HistoricalDatasetSummary(
            dataset_id="historical_2006_2025",
            total_observations=total,
            date_from=report["date_min"],
            date_to=report["date_max"],
            sensor_counts={
                "MODIS": int(raw_sensor_counts["MODIS"]),
                "VIIRS": viirs_total,
            },
            platforms=platforms,
            yearly_counts=yearly_counts,
            integrity=integrity,
            coverage_note=(
                "Geographic and daily completeness of the source archive "
                "has not yet been independently established."
            ),
            provenance_note=(
                "Exact source-product processing provenance remains "
                "unverified for some historical exported files."
            ),
        )

    except HTTPException:
        raise

    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Historical dataset report could not be validated: {exc}",
        ) from exc
