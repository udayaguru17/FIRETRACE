
from datetime import date, timedelta
import math
from pathlib import Path

import pyarrow.dataset as ds
from fastapi import HTTPException

from app.schemas.analytics import (
    AnalyticsConfidenceCount,
    AnalyticsPlatformCount,
    AnalyticsQuery,
    AnalyticsTemporalCount,
    AnalyticsYearCount,
    HistoricalAnalyticsResponse,
)
from app.schemas.observations import SatellitePlatform


PROJECT_ROOT = Path(__file__).resolve().parents[3]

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


COLUMNS = [
    "acquisition_date",
    "latitude",
    "longitude",
    "platform",
    "frp_original",
    "frp_valid",
    "confidence_scale",
    "confidence_original",
]
PLATFORM_NAME_MAPPING = {
    SatellitePlatform.MODIS_AQUA: "Aqua",
    SatellitePlatform.MODIS_TERRA: "Terra",
    SatellitePlatform.VIIRS_SUOMI_NPP: "Suomi-NPP",
    SatellitePlatform.VIIRS_NOAA_20: "NOAA-20",
}


def build_analytics_filter(query: AnalyticsQuery):
    expressions = [
        ds.field("acquisition_date") >= query.date_from,
        ds.field("acquisition_date") <= query.date_to,
    ]

    if query.west is not None:
        expressions.extend(
            [
                ds.field("longitude") >= query.west,
                ds.field("longitude") <= query.east,
                ds.field("latitude") >= query.south,
                ds.field("latitude") <= query.north,
            ]
        )

    if query.platforms:
        expressions.append(
            ds.field("platform").isin([
                PLATFORM_NAME_MAPPING[platform]
                for platform in query.platforms
            ])
        )

    combined = expressions[0]

    for expression in expressions[1:]:
        combined = combined & expression

    return combined


def confidence_category(scale, value):
    if scale not in ("numeric_0_100", "categorical"):
        raise ValueError(f"Unknown confidence scale in dataset: {scale}")
    if value is None:
        return "unreported"

    if scale == "numeric_0_100":
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return "unclassified"
        if not math.isfinite(numeric_value) or not 0 <= numeric_value <= 100:
            return "out of range"
        if numeric_value < 30:
            return "<30"
        if numeric_value < 60:
            return "30-59"
        if numeric_value < 80:
            return "60-79"
        return "80-100"

    category = str(value).strip()
    return category or "unreported"


def temporal_period_start(acquisition_date: date, interval: str) -> date:
    if interval == "week":
        return acquisition_date - timedelta(days=acquisition_date.weekday())
    return acquisition_date


def get_historical_analytics(
    query: AnalyticsQuery,
) -> HistoricalAnalyticsResponse:
    """Stream filtered historical records and calculate analytics."""

    if not PARQUET_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Historical Parquet dataset is unavailable.",
        )

    platform_counts = {
        platform: {
            "observation_count": 0,
            "frp_valid_observations": 0,
            "frp_sum_mw": 0.0,
            "maximum_frp_mw": None,
        }
        for platform in SatellitePlatform
    }
    temporal_counts = {}
    confidence_counts = {}
    yearly_counts = {}

    total_observations = 0
    frp_valid_observations = 0
    frp_invalid_observations = 0
    frp_sum_mw = 0.0
    maximum_frp_mw = None

    try:
        dataset = ds.dataset(
            str(PARQUET_PATH),
            format="parquet",
        )

        scanner = dataset.scanner(
            columns=COLUMNS,
            filter=build_analytics_filter(query),
            batch_size=100_000,
            use_threads=True,
        )

        for batch in scanner.to_batches():
            dates = batch.column("acquisition_date").to_pylist()
            platforms = batch.column("platform").to_pylist()
            frp_values = batch.column("frp_original").to_pylist()
            frp_valid_values = batch.column("frp_valid").to_pylist()
            confidence_scales = batch.column("confidence_scale").to_pylist()
            confidence_values = batch.column("confidence_original").to_pylist()

            for acquisition_date, platform_name, frp_value, frp_valid, confidence_scale, confidence_value in zip(
                dates,
                platforms,
                frp_values,
                frp_valid_values,
                confidence_scales,
                confidence_values,
            ):
                platform = PLATFORM_MAPPING.get(platform_name)

                if platform is None:
                    raise ValueError(
                        f"Unknown platform in dataset: {platform_name}"
                    )

                platform_values = platform_counts[platform]
                platform_values["observation_count"] += 1
                yearly_counts[acquisition_date.year] = (
                    yearly_counts.get(acquisition_date.year, 0) + 1
                )

                total_observations += 1

                try:
                    numeric_frp = float(frp_value)
                except (TypeError, ValueError):
                    numeric_frp = math.nan

                if frp_valid and math.isfinite(numeric_frp) and numeric_frp >= 0:
                    frp_valid_observations += 1
                    platform_values["frp_valid_observations"] += 1
                    platform_values["frp_sum_mw"] += numeric_frp
                    platform_maximum = platform_values["maximum_frp_mw"]
                    platform_values["maximum_frp_mw"] = (
                        numeric_frp
                        if platform_maximum is None
                        else max(platform_maximum, numeric_frp)
                    )
                    frp_sum_mw += numeric_frp
                    maximum_frp_mw = (
                        numeric_frp
                        if maximum_frp_mw is None
                        else max(maximum_frp_mw, numeric_frp)
                    )
                else:
                    frp_invalid_observations += 1

                period_start = temporal_period_start(
                    acquisition_date,
                    query.temporal_interval,
                )
                period_values = temporal_counts.setdefault(
                    period_start,
                    {
                        "observation_count": 0,
                        "modis_observation_count": 0,
                        "viirs_observation_count": 0,
                    },
                )
                period_values["observation_count"] += 1
                sensor_count_key = (
                    "modis_observation_count"
                    if platform in (
                        SatellitePlatform.MODIS_AQUA,
                        SatellitePlatform.MODIS_TERRA,
                    )
                    else "viirs_observation_count"
                )
                period_values[sensor_count_key] += 1

                confidence_key = (
                    confidence_scale,
                    confidence_category(confidence_scale, confidence_value),
                )
                confidence_counts[confidence_key] = (
                    confidence_counts.get(confidence_key, 0) + 1
                )

        platform_responses = []
        for platform, values in platform_counts.items():
            valid_count = values["frp_valid_observations"]
            platform_responses.append(
                AnalyticsPlatformCount(
                    platform=platform,
                    observation_count=values["observation_count"],
                    frp_valid_observations=valid_count,
                    average_frp_mw=(
                        values["frp_sum_mw"] / valid_count
                        if valid_count > 0
                        else None
                    ),
                    maximum_frp_mw=values["maximum_frp_mw"],
                )
            )

        return HistoricalAnalyticsResponse(
            date_from=query.date_from,
            date_to=query.date_to,
            temporal_interval=query.temporal_interval,
            total_observations=total_observations,
            platform_counts=platform_responses,
            yearly_counts=[
                AnalyticsYearCount(
                    year=year,
                    observation_count=count,
                )
                for year, count in sorted(yearly_counts.items())
            ],
            frp_valid_observations=frp_valid_observations,
            frp_invalid_observations=frp_invalid_observations,
            average_frp_mw=(
                frp_sum_mw / frp_valid_observations
                if frp_valid_observations > 0
                else None
            ),
            maximum_frp_mw=maximum_frp_mw,
            temporal_counts=[
                AnalyticsTemporalCount(
                    period_start=period_start,
                    **values,
                )
                for period_start, values in sorted(temporal_counts.items())
            ],
            confidence_counts=[
                AnalyticsConfidenceCount(
                    scale=scale,
                    category=category,
                    observation_count=count,
                )
                for (scale, category), count in sorted(confidence_counts.items())
            ],
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Historical analytics calculation failed: {exc}",
        ) from exc
