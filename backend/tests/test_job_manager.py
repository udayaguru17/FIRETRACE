
import pytest

from app.schemas.jobs import JobStatus
from app.services import job_manager


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    """Give every test its own temporary SQLite database."""

    database_path = tmp_path / "test_jobs.sqlite3"

    monkeypatch.setattr(
        job_manager,
        "DATABASE_PATH",
        database_path,
    )

    job_manager.initialize_job_database()

    return database_path


def create_test_job():
    return job_manager.create_job(
        job_type="terra_aqua_matching",
        parameters={
            "date_from": "2019-01-01",
            "date_to": "2019-01-02",
        },
    )


def test_create_job_starts_queued(isolated_database):
    job = create_test_job()

    assert job["status"] == JobStatus.QUEUED.value
    assert job["progress"] == 0
    assert job["finished_at"] is None


def test_queued_job_can_be_cancelled(isolated_database):
    job = create_test_job()

    cancelled = job_manager.cancel_job(job["job_id"])

    assert cancelled is not None
    assert cancelled["status"] == JobStatus.CANCELLED.value
    assert cancelled["finished_at"] is not None
    assert cancelled["progress_message"] == (
        "Cancelled before processing"
    )


def test_cancelled_queued_job_is_not_claimed(isolated_database):
    job = create_test_job()

    job_manager.cancel_job(job["job_id"])

    claimed = job_manager.claim_next_job()

    assert claimed is None


def test_running_job_can_be_cancelled(isolated_database):
    job = create_test_job()

    claimed = job_manager.claim_next_job()

    assert claimed is not None
    assert claimed["job_id"] == job["job_id"]
    assert claimed["status"] == JobStatus.RUNNING.value

    cancelled = job_manager.cancel_job(job["job_id"])

    assert cancelled is not None
    assert cancelled["status"] == JobStatus.CANCELLED.value
    assert job_manager.is_job_cancelled(job["job_id"]) is True


def test_cancelled_job_cannot_be_completed(isolated_database):
    job = create_test_job()

    job_manager.claim_next_job()
    job_manager.cancel_job(job["job_id"])

    completed = job_manager.complete_job(
        job["job_id"],
        {"candidate_pair_count": 100},
    )

    assert completed is False

    current = job_manager.get_job(job["job_id"])

    assert current["status"] == JobStatus.CANCELLED.value
    assert current["result"] is None


def test_cancelled_job_cannot_be_failed(isolated_database):
    job = create_test_job()

    job_manager.claim_next_job()
    job_manager.cancel_job(job["job_id"])

    failed = job_manager.fail_job(
        job["job_id"],
        "Test failure",
    )

    assert failed is False

    current = job_manager.get_job(job["job_id"])

    assert current["status"] == JobStatus.CANCELLED.value
    assert current["error"] is None


def test_cancelled_job_cannot_receive_progress(isolated_database):
    job = create_test_job()

    job_manager.claim_next_job()
    job_manager.cancel_job(job["job_id"])

    updated = job_manager.update_job_progress(
        job["job_id"],
        50,
        "This update should not happen",
    )

    assert updated is False

    current = job_manager.get_job(job["job_id"])

    assert current["status"] == JobStatus.CANCELLED.value
    assert current["progress"] == 0


def test_completed_job_cannot_be_cancelled(isolated_database):
    job = create_test_job()

    job_manager.claim_next_job()

    completed = job_manager.complete_job(
        job["job_id"],
        {"candidate_pair_count": 100},
    )

    assert completed is True

    result = job_manager.cancel_job(job["job_id"])

    assert result["status"] == JobStatus.COMPLETED.value
    assert result["progress"] == 100


def test_failed_job_cannot_be_cancelled(isolated_database):
    job = create_test_job()

    job_manager.claim_next_job()

    failed = job_manager.fail_job(
        job["job_id"],
        "Expected test error",
    )

    assert failed is True

    result = job_manager.cancel_job(job["job_id"])

    assert result["status"] == JobStatus.FAILED.value


def test_cancel_unknown_job_returns_none(isolated_database):
    result = job_manager.cancel_job(
        "00000000-0000-0000-0000-000000000000"
    )

    assert result is None
