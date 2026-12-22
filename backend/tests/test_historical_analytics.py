from datetime import date

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.schemas.analytics import AnalyticsQuery
from app.schemas.observations import SatellitePlatform
from app.services import historical_analytics


def test_regional_weekly_analytics_aggregates_real_filtered_rows(tmp_path, monkeypatch):
    parquet_path = tmp_path / "observations.parquet"
    pq.write_table(
        pa.table(
            {
                "acquisition_date": pa.array(
                    [
                        date(2020, 1, 1),
                        date(2020, 1, 2),
                        date(2020, 1, 8),
                        date(2020, 1, 4),
                    ],
                    type=pa.date32(),
                ),
                "latitude": [0.0, 0.5, 1.0, 0.0],
                "longitude": [0.0, 1.0, 0.5, 20.0],
                "platform": ["Terra", "Suomi-NPP", "Aqua", "NOAA-20"],
                "frp_original": [10.0, 20.0, None, 100.0],
                "frp_valid": [True, True, False, True],
                "confidence_scale": [
                    "categorical",
                    "numeric_0_100",
                    "categorical",
                    "numeric_0_100",
                ],
                "confidence_original": ["nominal", "82", "high", "65"],
            }
        ),
        parquet_path,
    )
    monkeypatch.setattr(historical_analytics, "PARQUET_PATH", parquet_path)
    query = AnalyticsQuery(
        date_from="2020-01-01",
        date_to="2020-01-08",
        west=-2,
        south=-2,
        east=2,
        north=2,
        temporal_interval="week",
    )

    result = historical_analytics.get_historical_analytics(query)

    assert result.total_observations == 3
    assert result.frp_valid_observations == 2
    assert result.frp_invalid_observations == 1
    assert result.average_frp_mw == 15
    assert result.maximum_frp_mw == 20
    assert [
        (item.period_start, item.observation_count, item.modis_observation_count, item.viirs_observation_count)
        for item in result.temporal_counts
    ] == [
        (date(2019, 12, 30), 2, 1, 1),
        (date(2020, 1, 6), 1, 1, 0),
    ]
    assert {
        (item.scale, item.category): item.observation_count
        for item in result.confidence_counts
    } == {
        ("categorical", "high"): 1,
        ("categorical", "nominal"): 1,
        ("numeric_0_100", "80-100"): 1,
    }

    modis_result = historical_analytics.get_historical_analytics(
        AnalyticsQuery(
            date_from="2020-01-01",
            date_to="2020-01-08",
            west=-2,
            south=-2,
            east=2,
            north=2,
            platforms=[SatellitePlatform.MODIS_TERRA],
        )
    )

    assert modis_result.total_observations == 1
    assert modis_result.platform_counts[0].platform == SatellitePlatform.MODIS_TERRA
    assert modis_result.platform_counts[0].average_frp_mw == 10
    assert modis_result.temporal_counts[0].modis_observation_count == 1
    assert modis_result.temporal_counts[0].viirs_observation_count == 0


def test_analytics_interval_rejects_unsupported_values():
    with pytest.raises(ValueError):
        AnalyticsQuery(
            date_from="2020-01-01",
            date_to="2020-01-08",
            temporal_interval="month",
        )
