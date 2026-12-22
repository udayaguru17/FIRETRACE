
import sys
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.schemas.jobs import (
    JobCreateRequest,
    JobListResponse,
    JobResponse,
    JobStatus,
)
from app.services.job_manager import (
    cancel_job,
    create_job,
    get_job,
    list_jobs,
)
PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.matching_job_metadata import parse_match_date_range


router = APIRouter(
    prefix="/api/jobs",
    tags=["Background Jobs"],
)


# Only registered job types can be submitted.
# More types will be added when their processors are implemented.
SUPPORTED_JOB_TYPES = {
    "terra_aqua_matching",
}


@router.post(
    "",
    response_model=JobResponse,
    status_code=202,
    summary="Submit a background processing job",
)
def submit_job(request: JobCreateRequest):
    """Create a queued job for the background worker."""

    if request.job_type not in SUPPORTED_JOB_TYPES:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Unsupported job type.",
                "supported_job_types": sorted(SUPPORTED_JOB_TYPES),
            },
        )

    try:
        parse_match_date_range(
            request.parameters.get("date_from"),
            request.parameters.get("date_to"),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return create_job(
        job_type=request.job_type,
        parameters=request.parameters,
    )


@router.get(
    "/{job_id}",
    response_model=JobResponse,
    summary="Get background job status",
)
def retrieve_job(job_id: str):
    """Retrieve the current state of a background job."""

    job = get_job(job_id)

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Background job not found.",
        )

    return job


@router.post(
    "/{job_id}/cancel",
    response_model=JobResponse,
    summary="Cancel a background processing job",
)
def cancel_background_job(job_id: str):
    """
    Cancel a queued or running job.

    A running job stops cooperatively at its next cancellation checkpoint.
    Terminal jobs are returned unchanged.
    """

    job = cancel_job(job_id)

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Background job not found.",
        )

    return job


@router.get(
    "",
    response_model=JobListResponse,
    summary="List recent background jobs",
)
def retrieve_jobs(
    status: JobStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """List recent jobs, optionally filtered by status."""

    jobs = list_jobs(
        status=status,
        limit=limit,
    )

    return JobListResponse(
        jobs=jobs,
        total=len(jobs),
    )
