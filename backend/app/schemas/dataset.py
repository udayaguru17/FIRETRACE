
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.observations import SatellitePlatform


class PlatformDatasetCount(BaseModel):
    platform: SatellitePlatform
    observation_count: int = Field(ge=0)


class YearlyDatasetCount(BaseModel):
    year: int = Field(ge=2006, le=2025)
    observation_count: int = Field(ge=0)


class DatasetIntegritySummary(BaseModel):
    null_required_values: dict[str, int]

    invalid_coordinates: int = Field(ge=0)
    invalid_dates: int = Field(ge=0)
    timestamp_mismatches: int = Field(ge=0)

    negative_frp: int = Field(ge=0)
    frp_valid_mismatches: int = Field(ge=0)


class HistoricalDatasetSummary(BaseModel):
    dataset_id: Literal["historical_2006_2025"]

    total_observations: int = Field(ge=0)

    date_from: date
    date_to: date

    sensor_counts: dict[str, int]
    platforms: list[PlatformDatasetCount]
    yearly_counts: list[YearlyDatasetCount]

    integrity: DatasetIntegritySummary

    coverage_note: str
    provenance_note: str
