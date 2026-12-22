
import json
import sqlite3

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.schemas.jobs import JobStatus


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DATABASE_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "diagnostics"
    / "firetrace_jobs.sqlite3"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    """Create a connection to the persistent job database."""

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30,
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")

    return connection


def initialize_job_database() -> None:
    """Create the job table and indexes if they do not exist."""

    with get_connection() as connection:
        connection.execute("PRAGMA journal_mode = WAL")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                job_type TEXT NOT NULL,

                status TEXT NOT NULL CHECK (
                    status IN (
                        'queued',
                        'running',
                        'completed',
                        'failed',
                        'cancelled'
                    )
                ),

                parameters_json TEXT NOT NULL,

                progress INTEGER NOT NULL DEFAULT 0
                    CHECK (progress BETWEEN 0 AND 100),

                progress_message TEXT,
                result_json TEXT,
                error TEXT,

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_jobs_status_created
            ON jobs(status, created_at)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_jobs_created
            ON jobs(created_at DESC)
            """
        )


def _serialize_job(row: sqlite3.Row) -> dict:
    """Convert a database row into a JSON-compatible job object."""

    return {
        "job_id": row["job_id"],
        "job_type": row["job_type"],
        "status": row["status"],
        "parameters": json.loads(row["parameters_json"]),
        "progress": row["progress"],
        "progress_message": row["progress_message"],
        "result": (
            json.loads(row["result_json"])
            if row["result_json"] is not None
            else None
        ),
        "error": row["error"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


def create_job(
    job_type: str,
    parameters: dict,
) -> dict:
    """Create a new queued background job."""

    initialize_job_database()

    job_id = str(uuid4())
    now = _now()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO jobs (
                job_id,
                job_type,
                status,
                parameters_json,
                progress,
                progress_message,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                job_type,
                JobStatus.QUEUED.value,
                json.dumps(parameters),
                0,
                "Waiting for a worker",
                now,
                now,
            ),
        )

        row = connection.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

    return _serialize_job(row)


def get_job(job_id: str) -> dict | None:
    """Retrieve one job by its ID."""

    initialize_job_database()

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

    if row is None:
        return None

    return _serialize_job(row)


def list_jobs(
    status: JobStatus | None = None,
    limit: int = 50,
) -> list[dict]:
    """Retrieve the newest jobs, optionally filtered by status."""

    initialize_job_database()

    limit = max(1, min(limit, 100))

    with get_connection() as connection:
        if status is None:
            rows = connection.execute(
                """
                SELECT *
                FROM jobs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT *
                FROM jobs
                WHERE status = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (status.value, limit),
            ).fetchall()

    return [_serialize_job(row) for row in rows]


def claim_next_job() -> dict | None:
    """
    Atomically claim the oldest queued job.

    BEGIN IMMEDIATE prevents two workers from claiming the same job.
    """

    initialize_job_database()

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        row = connection.execute(
            """
            SELECT job_id
            FROM jobs
            WHERE status = ?
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (JobStatus.QUEUED.value,),
        ).fetchone()

        if row is None:
            return None

        job_id = row["job_id"]
        now = _now()

        cursor = connection.execute(
            """
            UPDATE jobs
            SET
                status = ?,
                progress = 0,
                progress_message = ?,
                started_at = ?,
                updated_at = ?,
                finished_at = NULL,
                error = NULL,
                result_json = NULL
            WHERE job_id = ?
              AND status = ?
            """,
            (
                JobStatus.RUNNING.value,
                "Worker started processing",
                now,
                now,
                job_id,
                JobStatus.QUEUED.value,
            ),
        )

        if cursor.rowcount != 1:
            return None

        claimed = connection.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

        return _serialize_job(claimed)


def cancel_job(job_id: str) -> dict | None:
    """
    Cancel a queued or running job.

    Queued jobs are cancelled immediately.
    Running jobs receive a cooperative cancellation request.

    Returns the updated job, or None if the job does not exist.
    Terminal jobs are returned unchanged.
    """

    initialize_job_database()

    now = _now()

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        row = connection.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

        if row is None:
            return None

        status = row["status"]

        if status == JobStatus.QUEUED.value:
            connection.execute(
                """
                UPDATE jobs
                SET
                    status = ?,
                    progress_message = ?,
                    updated_at = ?,
                    finished_at = ?
                WHERE job_id = ?
                  AND status = ?
                """,
                (
                    JobStatus.CANCELLED.value,
                    "Cancelled before processing",
                    now,
                    now,
                    job_id,
                    JobStatus.QUEUED.value,
                ),
            )

        elif status == JobStatus.RUNNING.value:
            connection.execute(
                """
                UPDATE jobs
                SET
                    status = ?,
                    progress_message = ?,
                    updated_at = ?,
                    finished_at = ?
                WHERE job_id = ?
                  AND status = ?
                """,
                (
                    JobStatus.CANCELLED.value,
                    "Cancellation requested; worker will stop at its next checkpoint",
                    now,
                    now,
                    job_id,
                    JobStatus.RUNNING.value,
                ),
            )

        updated = connection.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

    return _serialize_job(updated)


def is_job_cancelled(job_id: str) -> bool:
    """Return True when a job has been marked as cancelled."""

    initialize_job_database()

    with get_connection() as connection:
        row = connection.execute(
            "SELECT status FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()

    if row is None:
        return True

    return row["status"] == JobStatus.CANCELLED.value


def update_job_progress(
    job_id: str,
    progress: int,
    message: str,
) -> bool:
    """Persist progress for a running job."""

    initialize_job_database()

    progress = max(0, min(int(progress), 99))

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE jobs
            SET
                progress = ?,
                progress_message = ?,
                updated_at = ?
            WHERE job_id = ?
              AND status = ?
            """,
            (
                progress,
                message,
                _now(),
                job_id,
                JobStatus.RUNNING.value,
            ),
        )

    return cursor.rowcount == 1


def complete_job(
    job_id: str,
    result: dict,
) -> bool:
    """Mark a running job as completed and store its result."""

    initialize_job_database()

    now = _now()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE jobs
            SET
                status = ?,
                progress = 100,
                progress_message = ?,
                result_json = ?,
                error = NULL,
                updated_at = ?,
                finished_at = ?
            WHERE job_id = ?
              AND status = ?
            """,
            (
                JobStatus.COMPLETED.value,
                "Job completed successfully",
                json.dumps(result, default=str),
                now,
                now,
                job_id,
                JobStatus.RUNNING.value,
            ),
        )

    return cursor.rowcount == 1


def fail_job(
    job_id: str,
    error: str,
) -> bool:
    """Mark a running job as failed."""

    initialize_job_database()

    now = _now()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE jobs
            SET
                status = ?,
                progress_message = ?,
                error = ?,
                updated_at = ?,
                finished_at = ?
            WHERE job_id = ?
              AND status = ?
            """,
            (
                JobStatus.FAILED.value,
                "Job failed",
                error[:10000],
                now,
                now,
                job_id,
                JobStatus.RUNNING.value,
            ),
        )

    return cursor.rowcount == 1
