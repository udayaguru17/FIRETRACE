
from __future__ import annotations

import logging
import sys
import time
import traceback
from pathlib import Path

# Make the FIRETRACE project root importable when the worker
# is launched from the backend directory.
PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.job_manager import (
    claim_next_job,
    complete_job,
    fail_job,
    initialize_job_database,
    is_job_cancelled,
    update_job_progress,
)

from scripts.run_terra_aqua_matching import (
    JobCancelledError,
    ensure_current_matcher_source,
    process_terra_aqua_matching,
)
from scripts.matching_job_metadata import parse_match_date_range


POLL_INTERVAL_SECONDS = 3

logger = logging.getLogger("firetrace.worker")


def validate_job_parameters(parameters: dict) -> tuple[str, str]:
    """Validate the date parameters required by Terra-Aqua matching."""

    if not isinstance(parameters, dict):
        raise ValueError("Job parameters must be a JSON object.")

    date_from = parameters.get("date_from")
    date_to = parameters.get("date_to")

    if not isinstance(date_from, str) or not isinstance(date_to, str):
        raise ValueError(
            "Both date_from and date_to are required as YYYY-MM-DD strings."
        )

    try:
        parse_match_date_range(date_from, date_to)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc

    return date_from, date_to


def process_job(job: dict) -> None:
    """Execute one claimed background job."""

    job_id = job["job_id"]
    job_type = job["job_type"]

    logger.info(
        "Starting job %s (type=%s)",
        job_id,
        job_type,
    )

    try:
        # A cancellation may arrive after the worker claims the job
        # but before the processor starts.
        if is_job_cancelled(job_id):
            logger.info("Job %s was cancelled before processing.", job_id)
            return

        if job_type != "terra_aqua_matching":
            raise ValueError(
                f"Unsupported worker job type: {job_type}"
            )

        ensure_current_matcher_source()

        date_from, date_to = validate_job_parameters(
            job["parameters"]
        )

        output_dir = (
            PROJECT_ROOT
            / "datasets"
            / "processed"
            / "diagnostics"
            / "jobs"
            / job_id
        )

        def progress_callback(
            progress: int,
            message: str,
        ) -> None:
            updated = update_job_progress(
                job_id,
                progress,
                message,
            )

            if updated:
                logger.info(
                    "Job %s: %s%% - %s",
                    job_id,
                    progress,
                    message,
                )
            elif is_job_cancelled(job_id):
                logger.info(
                    "Job %s cancellation detected during progress update.",
                    job_id,
                )
            else:
                logger.warning(
                    "Could not update progress for job %s",
                    job_id,
                )

        result = process_terra_aqua_matching(
            date_from=date_from,
            date_to=date_to,
            output_dir=output_dir,
            progress_callback=progress_callback,
            cancellation_check=lambda: is_job_cancelled(job_id),
            defer_completion_marker=True,
        )

        # Cancellation can arrive immediately after the processor
        # returns, so the database status remains the final authority.
        completed = complete_job(job_id, result)

        if completed:
            try:
                (output_dir / ".INCOMPLETE").unlink()
            except OSError:
                logger.exception(
                    "Job %s was recorded as completed, but its output "
                    "completion marker could not be removed.",
                    job_id,
                )

            logger.info(
                "Job %s completed successfully. Candidate pairs: %s",
                job_id,
                result.get("candidate_pair_count", "unknown"),
            )
        elif is_job_cancelled(job_id):
            logger.info(
                "Job %s was cancelled before completion could be recorded.",
                job_id,
            )
        else:
            logger.warning(
                "Job %s finished processing, but its database "
                "status was no longer running.",
                job_id,
            )

    except JobCancelledError:
        # The API has already marked the job as cancelled.
        # Do not mark it as failed.
        logger.info(
            "Job %s stopped after receiving a cancellation request.",
            job_id,
        )

    except Exception as exc:
        error_message = (
            f"{type(exc).__name__}: {exc}\n\n"
            f"{traceback.format_exc()}"
        )

        failed = fail_job(job_id, error_message)

        if failed:
            logger.exception(
                "Job %s failed",
                job_id,
            )
        elif is_job_cancelled(job_id):
            logger.info(
                "Job %s was cancelled while an exception was being handled.",
                job_id,
            )
        else:
            logger.exception(
                "Job %s encountered an error, but its status "
                "was no longer running.",
                job_id,
            )


def run_worker() -> None:
    """Continuously poll SQLite and process queued jobs."""

    initialize_job_database()

    logger.info("FIRETRACE background worker started.")
    logger.info("Polling interval: %s seconds", POLL_INTERVAL_SECONDS)

    while True:
        try:
            job = claim_next_job()

            if job is None:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            process_job(job)

        except KeyboardInterrupt:
            logger.info("Worker shutdown requested.")
            break

        except Exception:
            logger.exception(
                "Worker loop encountered an unexpected error."
            )
            time.sleep(POLL_INTERVAL_SECONDS)

    logger.info("FIRETRACE background worker stopped.")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    run_worker()
