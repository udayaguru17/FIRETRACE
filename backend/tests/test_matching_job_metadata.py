import pytest

from scripts.matching_job_metadata import (
    ALGORITHM_VERSION,
    MAX_MATCH_DATE_SPAN_DAYS,
    MAX_MATCH_INPUT_ROWS,
    build_run_metadata,
    enforce_input_row_limit,
    matching_source_files,
    parse_match_date_range,
    reserve_output_directory,
    source_sha256,
    verify_loaded_source,
)


def test_date_range_accepts_the_maximum_inclusive_span():
    start, end = parse_match_date_range(
        "2019-01-01",
        "2019-01-31",
    )

    assert (end - start).days + 1 == MAX_MATCH_DATE_SPAN_DAYS


def test_date_range_rejects_a_span_over_the_safety_limit():
    with pytest.raises(ValueError, match="31 inclusive calendar days"):
        parse_match_date_range("2019-01-01", "2019-02-01")


def test_input_row_limit_accepts_the_cap_and_rejects_the_next_row():
    assert enforce_input_row_limit(MAX_MATCH_INPUT_ROWS) == MAX_MATCH_INPUT_ROWS

    with pytest.raises(ValueError, match="500,001.*500,000-row safety limit"):
        enforce_input_row_limit(MAX_MATCH_INPUT_ROWS + 1)


@pytest.mark.parametrize(
    ("date_from", "date_to", "message"),
    [
        ("2019-1-01", "2019-01-02", "Invalid date format"),
        ("2019-01-03", "2019-01-02", "on or after"),
        (None, "2019-01-02", "required as YYYY-MM-DD"),
    ],
)
def test_date_range_rejects_invalid_input(date_from, date_to, message):
    with pytest.raises(ValueError, match=message):
        parse_match_date_range(date_from, date_to)


def test_loaded_source_verification_detects_code_changes(tmp_path):
    source_file = tmp_path / "matcher.py"
    source_file.write_text("version = 1\n", encoding="utf-8")
    loaded_hash = source_sha256([source_file])

    assert verify_loaded_source([source_file], loaded_hash) == loaded_hash

    source_file.write_text("version = 2\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="Restart the background worker"):
        verify_loaded_source([source_file], loaded_hash)


def test_matching_source_hash_includes_worker_and_api_code(tmp_path):
    source_files = matching_source_files(tmp_path)
    for source_file in source_files:
        source_file.parent.mkdir(parents=True, exist_ok=True)
        source_file.write_text("version = 1\n", encoding="utf-8")

    worker_file = next(path for path in source_files if path.name == "job_worker.py")
    loaded_hash = source_sha256(source_files)
    worker_file.write_text("version = 2\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Restart the background worker"):
        verify_loaded_source(source_files, loaded_hash)

    assert any(path.name == "jobs.py" for path in source_files)


def test_run_metadata_contains_provenance_limits_and_thresholds():
    metadata = build_run_metadata(
        date_from="2019-01-01",
        date_to="2019-01-01",
        algorithm_source_sha256="a" * 64,
        algorithm_source_files=[
            "run_terra_aqua_matching.py",
            "job_worker.py",
        ],
        input_dataset_path="datasets/processed/fire_observations.parquet",
        input_dataset_size_bytes=1234,
        input_dataset_modified_at_utc="2019-01-02T00:00:00+00:00",
        thresholds={"maximum_distance_km": 10.0},
        resource_limits={"maximum_input_rows": MAX_MATCH_INPUT_ROWS},
    )

    assert metadata["algorithm_version"] == ALGORITHM_VERSION
    assert metadata["algorithm_source_sha256"] == "a" * 64
    assert metadata["algorithm_source_files"] == [
        "run_terra_aqua_matching.py",
        "job_worker.py",
    ]
    assert metadata["date_from"] == metadata["date_to"] == "2019-01-01"
    assert metadata["requested_date_span_days"] == 1
    assert metadata["input_dataset"]["content_hash_recorded"] is False
    assert metadata["thresholds"] == {"maximum_distance_km": 10.0}
    assert metadata["resource_limits"] == {
        "maximum_input_rows": MAX_MATCH_INPUT_ROWS
    }


def test_output_reservation_prevents_overwrite_and_marks_incomplete(tmp_path):
    output_path, incomplete_marker = reserve_output_directory(
        tmp_path / "job-output"
    )
    partial_file = output_path / "candidate_pairs.csv.partial"
    partial_file.write_text("partial\n", encoding="utf-8")

    assert incomplete_marker.exists()
    with pytest.raises(FileExistsError):
        reserve_output_directory(output_path)
    assert partial_file.read_text(encoding="utf-8") == "partial\n"
