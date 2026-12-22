from pathlib import Path

import pytest

from app.workers import job_worker


@pytest.mark.parametrize(
    ("database_commit_succeeds", "marker_should_remain"),
    [(True, False), (False, True)],
)
def test_worker_clears_output_marker_only_after_job_commit(
    tmp_path,
    monkeypatch,
    database_commit_succeeds,
    marker_should_remain,
):
    job_id = "test-job"
    output_dir = (
        tmp_path
        / "datasets"
        / "processed"
        / "diagnostics"
        / "jobs"
        / job_id
    )
    marker = output_dir / ".INCOMPLETE"

    monkeypatch.setattr(job_worker, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(job_worker, "ensure_current_matcher_source", lambda: "hash")
    monkeypatch.setattr(job_worker, "is_job_cancelled", lambda _: False)
    monkeypatch.setattr(
        job_worker,
        "complete_job",
        lambda *_: database_commit_succeeds,
    )

    def fake_process(**kwargs):
        assert kwargs["defer_completion_marker"] is True
        kwargs["output_dir"] = Path(kwargs["output_dir"])
        kwargs["output_dir"].mkdir(parents=True)
        (kwargs["output_dir"] / ".INCOMPLETE").touch()
        return {
            "candidate_pair_count": 0,
            "output_directory": str(kwargs["output_dir"]),
        }

    monkeypatch.setattr(
        job_worker,
        "process_terra_aqua_matching",
        fake_process,
    )

    job_worker.process_job(
        {
            "job_id": job_id,
            "job_type": "terra_aqua_matching",
            "parameters": {
                "date_from": "2019-01-01",
                "date_to": "2019-01-01",
            },
        }
    )

    assert marker.exists() is marker_should_remain
