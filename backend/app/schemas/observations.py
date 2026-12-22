
from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SatellitePlatform(str, Enum):
    MODIS_TERRA = "MODIS_TERRA"
    MODIS_AQUA = "MODIS_AQUA"
    VIIRS_SUOMI_NPP = "VIIRS_SUOMI_NPP"
    VIIRS_NOAA_20 = "VIIRS_NOAA_20"


class ObservationQuery(BaseModel):
    """Filters accepted by observation API endpoints."""

    model_config = ConfigDict(extra="forbid")

    date_from: date | None = None
    date_to: date | None = None

    platforms: list[SatellitePlatform] | None = None

    west: float | None = Field(default=None, ge=-180, le=180)
    south: float | None = Field(default=None, ge=-90, le=90)
    east: float | None = Field(default=None, ge=-180, le=180)
    north: float | None = Field(default=None, ge=-90, le=90)

    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_filters(self):
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("date_from cannot be after date_to")

        bounds = [self.west, self.south, self.east, self.north]

        if any(value is not None for value in bounds):
            if any(value is None for value in bounds):
                raise ValueError(
                    "All four bounding-box values are required together"
                )

            if self.west >= self.east:
                raise ValueError("west must be less than east")

            if self.south >= self.north:
                raise ValueError("south must be less than north")

        return self


class ObservationRecord(BaseModel):
    """Standardized satellite active-fire observation."""

    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

    acquisition_date: date
    acquisition_time_utc: str
    acquisition_datetime_utc: datetime

    sensor: Literal["MODIS", "VIIRS"]
    platform: SatellitePlatform

    confidence_original: float | str | None = None
    confidence_scale: Literal[
        "numeric_0_100",
        "categorical",
    ]

    frp_mw: float | None = None
    frp_valid: bool

    daynight: str | None = None
    type_original: int | None = None

    modis_brightness: float | None = None
    modis_bright_t31: float | None = None

    viirs_bright_ti4: float | None = None
    viirs_bright_ti5: float | None = None


class ObservationPage(BaseModel):
    """Paginated observation response."""

    items: list[ObservationRecord]

    # None means an exact count was not calculated.
    total: int | None = Field(default=None, ge=0)

    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    has_more: bool


class PlatformObservationCount(BaseModel):
    platform: SatellitePlatform
    observation_count: int = Field(ge=0)


class ObservationSummary(BaseModel):
    """Summary statistics for the selected observations."""

    total_observations: int = Field(ge=0)

    date_from: date | None = None
    date_to: date | None = None

    platforms: list[PlatformObservationCount]

    frp_valid_observations: int = Field(ge=0)
    frp_invalid_observations: int = Field(ge=0)
