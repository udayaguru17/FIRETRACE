
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.observations import SatellitePlatform


class AnalyticsQuery(BaseModel):
    """Filters for historical observation analytics."""

    date_from: date
    date_to: date

    west: float | None = Field(default=None, ge=-180, le=180)
    south: float | None = Field(default=None, ge=-90, le=90)
    east: float | None = Field(default=None, ge=-180, le=180)
    north: float | None = Field(default=None, ge=-90, le=90)
    platforms: list[SatellitePlatform] | None = None
    temporal_interval: Literal["day", "week"] = "day"

    @model_validator(mode="after")
    def validate_filters(self):
        if self.date_from > self.date_to:
            raise ValueError("date_from cannot be after date_to")

        if self.date_from.year < 2006 or self.date_to.year > 2025:
            raise ValueError(
                "Analytics dates must be within 2006-01-01 and 2025-12-31"
            )

        bounds = [self.west, self.south, self.east, self.north]

        if any(value is not None for value in bounds):
            if any(value is None for value in bounds):
                raise ValueError(
                    "All four geographic bounds are required together"
                )

            if self.west >= self.east:
                raise ValueError("west must be less than east")

            if self.south >= self.north:
                raise ValueError("south must be less than north")

        return self


class AnalyticsPlatformCount(BaseModel):
    platform: SatellitePlatform
    observation_count: int = Field(ge=0)
    frp_valid_observations: int = Field(ge=0)
    average_frp_mw: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    maximum_frp_mw: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class AnalyticsYearCount(BaseModel):
    year: int = Field(ge=2006, le=2025)
    observation_count: int = Field(ge=0)


class AnalyticsTemporalCount(BaseModel):
    period_start: date
    observation_count: int = Field(ge=0)
    modis_observation_count: int = Field(ge=0)
    viirs_observation_count: int = Field(ge=0)


class AnalyticsConfidenceCount(BaseModel):
    scale: Literal["numeric_0_100", "categorical"]
    category: str
    observation_count: int = Field(ge=0)


class HistoricalAnalyticsResponse(BaseModel):
    date_from: date
    date_to: date
    temporal_interval: Literal["day", "week"]

    total_observations: int = Field(ge=0)

    platform_counts: list[AnalyticsPlatformCount]
    yearly_counts: list[AnalyticsYearCount]

    frp_valid_observations: int = Field(ge=0)
    frp_invalid_observations: int = Field(ge=0)
    average_frp_mw: float | None = Field(ge=0, allow_inf_nan=False)
    maximum_frp_mw: float | None = Field(ge=0, allow_inf_nan=False)
    temporal_counts: list[AnalyticsTemporalCount]
    confidence_counts: list[AnalyticsConfidenceCount]
