
from fastapi import APIRouter

from app.schemas.dataset import HistoricalDatasetSummary
from app.services.dataset_summary import get_historical_dataset_summary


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
