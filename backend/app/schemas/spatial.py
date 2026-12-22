
from datetime import date

from pydantic import BaseModel, Field, model_validator
from app.schemas.observations import SatellitePlatform


class SpatialGridQuery(BaseModel):
    """Date and viewport filters for spatial grid aggregation."""

    date_from: date
    date_to: date

    west: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    north: float = Field(ge=-90, le=90)

    cell_size_m: int = Field(default=1000, ge=1000, le=100000)
    platforms: list[SatellitePlatform] | None = None

    @model_validator(mode="after")
    def validate_query(self):
        if self.date_from > self.date_to:
            raise ValueError("date_from cannot be after date_to")

        if self.date_from.year < 2006 or self.date_to.year > 2025:
            raise ValueError("Dates must be within 2006–2025")

        if self.west >= self.east:
            raise ValueError("west must be less than east")

        if self.south >= self.north:
            raise ValueError("south must be less than north")

        return self


class SpatialGridCell(BaseModel):
    grid_x: int
    grid_y: int

    center_longitude: float
    center_latitude: float

    # Closed GeoJSON polygon ring: [longitude, latitude].
    polygon_coordinates: list[list[float]]

    observation_count: int = Field(ge=0)

    modis_terra_count: int = Field(ge=0)
    modis_aqua_count: int = Field(ge=0)
    suomi_npp_count: int = Field(ge=0)
    noaa_20_count: int = Field(ge=0)

    valid_frp_count: int = Field(ge=0)
    mean_frp_mw: float | None = None
    total_frp_mw: float | None = None


class SpatialGridResponse(BaseModel):
    date_from: date
    date_to: date

    coordinate_reference_system: str = "EPSG:6933"
    cell_size_m: int

    total_observations: int = Field(ge=0)
    total_cells: int = Field(ge=0)

    cells: list[SpatialGridCell]

    aggregation_note: str = (
        "Cells represent satellite active-fire observations, "
        "not confirmed individual fires."
    )
