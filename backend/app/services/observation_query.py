
import math
from pathlib import Path

import pyarrow.dataset as ds
from fastapi import HTTPException

from app.schemas.observations import (
    ObservationPage,
    ObservationQuery,
    ObservationRecord,
    SatellitePlatform,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

PARQUET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)


PLATFORM_MAPPING = {
    SatellitePlatform.MODIS_AQUA: "Aqua",
    SatellitePlatform.MODIS_TERRA: "Terra",
    SatellitePlatform.VIIRS_SUOMI_NPP: "Suomi-NPP",
    SatellitePlatform.VIIRS_NOAA_20: "NOAA-20",
}


PLATFORM_ENUM_MAPPING = {
    value: key for key, value in PLATFORM_MAPPING.items()
}


COLUMNS = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_time_utc",
    "acquisition_datetime_utc",
    "sensor",
    "platform",
    "confidence_original",
    "confidence_scale",
    "frp_original",
    "frp_valid",
    "daynight",
    "type_original",
    "modis_brightness",
    "modis_bright_t31",
    "viirs_bright_ti4",
    "viirs_bright_ti5",
]


def optional_float(value):
    if value is None:
        return None

    result = float(value)
    return result if math.isfinite(result) else None


def optional_int(value):
    if value is None:
        return None

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_sensor(sensor_value):
    """Return the sensor family while preserving platform separately."""

    if sensor_value == "MODIS":
        return "MODIS"

    if sensor_value in ("VIIRS", "SUOMI_NPP", "NOAA_20"):
        return "VIIRS"

    raise ValueError(f"Unknown sensor value in dataset: {sensor_value}")


def build_filter(query: ObservationQuery):
    expressions = []

    if query.date_from is not None:
        expressions.append(
            ds.field("acquisition_date") >= query.date_from
        )

    if query.date_to is not None:
        expressions.append(
            ds.field("acquisition_date") <= query.date_to
        )

    if query.platforms:
        platform_names = [
            PLATFORM_MAPPING[platform]
            for platform in query.platforms
        ]

        expressions.append(
            ds.field("platform").isin(platform_names)
        )

    if query.west is not None:
        expressions.extend(
            [
                ds.field("longitude") >= query.west,
                ds.field("longitude") <= query.east,
                ds.field("latitude") >= query.south,
                ds.field("latitude") <= query.north,
            ]
        )

    if not expressions:
        return None

    combined = expressions[0]

    for expression in expressions[1:]:
        combined = combined & expression

    return combined


def get_observations(query: ObservationQuery) -> ObservationPage:
    """Retrieve a page of real observations from the historical Parquet archive."""

    if not PARQUET_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Historical observation dataset is unavailable.",
        )

    try:
        dataset = ds.dataset(
            str(PARQUET_PATH),
            format="parquet",
        )

        scanner = dataset.scanner(
            columns=COLUMNS,
            filter=build_filter(query),
            batch_size=10_000,
            use_threads=True,
        )

        items = []
        rows_to_skip = query.offset
        target_rows = query.limit + 1

        for batch in scanner.to_batches():
            for row in batch.to_pylist():
                if rows_to_skip > 0:
                    rows_to_skip -= 1
                    continue

                platform_name = row["platform"]

                record = ObservationRecord(
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    acquisition_date=row["acquisition_date"],
                    acquisition_time_utc=row["acquisition_time_utc"],
                    acquisition_datetime_utc=row[
                        "acquisition_datetime_utc"
                    ],
                    sensor=normalize_sensor(row["sensor"]),
                    platform=PLATFORM_ENUM_MAPPING[platform_name],
                    confidence_original=row["confidence_original"],
                    confidence_scale=row["confidence_scale"],
                    frp_mw=optional_float(row["frp_original"]),
                    frp_valid=row["frp_valid"],
                    daynight=row["daynight"],
                    type_original=optional_int(row["type_original"]),
                    modis_brightness=optional_float(
                        row["modis_brightness"]
                    ),
                    modis_bright_t31=optional_float(
                        row["modis_bright_t31"]
                    ),
                    viirs_bright_ti4=optional_float(
                        row["viirs_bright_ti4"]
                    ),
                    viirs_bright_ti5=optional_float(
                        row["viirs_bright_ti5"]
                    ),
                )

                items.append(record)

                if len(items) >= target_rows:
                    break

            if len(items) >= target_rows:
                break

        has_more = len(items) > query.limit
        items = items[:query.limit]

        return ObservationPage(
            items=items,
            total=None,
            limit=query.limit,
            offset=query.offset,
            has_more=has_more,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Observation query failed: {exc}",
        ) from exc
