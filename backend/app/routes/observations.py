
from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas.analytics import (
    AnalyticsQuery,
    HistoricalAnalyticsResponse,
)
from app.schemas.dataset import HistoricalDatasetSummary
from app.schemas.observations import ObservationPage, ObservationQuery
from app.schemas.spatial import SpatialGridQuery, SpatialGridResponse

from app.services.dataset_summary import get_historical_dataset_summary
from app.services.historical_analytics import get_historical_analytics
from app.services.observation_query import get_observations
from app.services.spatial_aggregation import get_spatial_grid


router = APIRouter(
    prefix="/api/observations",
    tags=["Observations"],
)


@router.get(
    "/summary",
    response_model=HistoricalDatasetSummary,
    summary="Get historical global observation summary",
)
def historical_observation_summary():
    """Return validated summary statistics for the 2006–2025 archive."""
    return get_historical_dataset_summary()


@router.get(
    "/analytics",
    response_model=HistoricalAnalyticsResponse,
    summary="Calculate filtered historical fire analytics",
)
def historical_observation_analytics(
    query: Annotated[AnalyticsQuery, Query()],
):
    """Calculate real historical analytics using date and geographic filters."""
    return get_historical_analytics(query)


@router.get(
    "/spatial-grid",
    response_model=SpatialGridResponse,
    summary="Get spatially aggregated satellite fire observations",
)
def spatial_observation_grid(
    query: Annotated[SpatialGridQuery, Query()],
):
    """Aggregate historical observations into projected spatial grid cells."""
    return get_spatial_grid(query)


@router.get(
    "",
    response_model=ObservationPage,
    summary="Query historical satellite fire observations",
)
def query_observations(
    query: Annotated[ObservationQuery, Query()],
):
    """Retrieve real observations with date, platform and geographic filters."""
    return get_observations(query)
