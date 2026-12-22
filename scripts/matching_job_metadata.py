from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Iterable, Mapping


ALGORITHM_VERSION = "terra-aqua-candidate-v2"
MAX_MATCH_DATE_SPAN_DAYS = 31
MAX_MATCH_INPUT_ROWS = 500_000
MAX_SPATIAL_NEIGHBOR_PAIRS = 1_000_000
ROW_COUNT_BATCH_SIZE = 8_192


def matching_source_files(project_root: str | Path) -> tuple[Path, ...]:
    root = Path(project_root)
    return (
        root / "scripts" / "run_terra_aqua_matching.py",
        root / "scripts" / "matching_job_metadata.py",
        root / "backend" / "app" / "workers" / "job_worker.py",
        root / "backend" / "app" / "routes" / "jobs.py",
    )


def enforce_input_row_limit(row_count: int) -> int:
    if row_count > MAX_MATCH_INPUT_ROWS:
        raise ValueError(
            f"The selected date window contains {row_count:,} Terra/Aqua rows, "
            f"above the {MAX_MATCH_INPUT_ROWS:,}-row safety limit. "
            "Narrow the date range."
        )
    return row_count


def parse_match_date_range(
    date_from: object,
    date_to: object,
) -> tuple[date, date]:
    """Validate an inclusive matching date range and enforce its span limit."""

    if not isinstance(date_from, str) or not isinstance(date_to, str):
        raise ValueError(
            "Both date_from and date_to are required as YYYY-MM-DD strings."
        )

    try:
        start = date.fromisoformat(date_from)
        end = date.fromisoformat(date_to)
    except ValueError as exc:
        raise ValueError("Invalid date format. Use YYYY-MM-DD.") from exc

    if start.isoformat() != date_from or end.isoformat() != date_to:
        raise ValueError("Dates must use the exact YYYY-MM-DD format.")

    if end < start:
        raise ValueError("date_to must be on or after date_from.")

    inclusive_days = (end - start).days + 1
    if inclusive_days > MAX_MATCH_DATE_SPAN_DAYS:
        raise ValueError(
            "Matching jobs are limited to "
            f"{MAX_MATCH_DATE_SPAN_DAYS} inclusive calendar days."
        )

    return start, end


def reserve_output_directory(output_path: str | Path) -> tuple[Path, Path]:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.mkdir(exist_ok=False)

    incomplete_marker = path / ".INCOMPLETE"
    incomplete_marker.touch(exist_ok=False)
    return path, incomplete_marker


def build_run_metadata(
    *,
    date_from: str,
    date_to: str,
    algorithm_source_sha256: str,
    algorithm_source_files: Iterable[str | Path],
    input_dataset_path: str,
    input_dataset_size_bytes: int,
    input_dataset_modified_at_utc: str,
    thresholds: Mapping[str, object],
    resource_limits: Mapping[str, int],
) -> dict[str, object]:
    start, end = parse_match_date_range(date_from, date_to)
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "algorithm_source_sha256": algorithm_source_sha256,
        "algorithm_source_files": [
            Path(path).name for path in algorithm_source_files
        ],
        "input_dataset": {
            "path": input_dataset_path,
            "size_bytes": input_dataset_size_bytes,
            "modified_at_utc": input_dataset_modified_at_utc,
            "content_hash_recorded": False,
        },
        "date_from": date_from,
        "date_to": date_to,
        "requested_date_span_days": (end - start).days + 1,
        "thresholds": dict(thresholds),
        "resource_limits": dict(resource_limits),
    }


def source_sha256(paths: Iterable[str | Path]) -> str:
    """Hash the named source files in a stable order."""

    digest = hashlib.sha256()
    ordered_paths = sorted(
        (Path(path) for path in paths),
        key=lambda path: path.name,
    )

    for path in ordered_paths:
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")

    return digest.hexdigest()


def verify_loaded_source(
    paths: Iterable[str | Path],
    loaded_sha256: str,
) -> str:
    """Fail if a long-running worker has stale matching code loaded."""

    current_sha256 = source_sha256(paths)
    if current_sha256 != loaded_sha256:
        raise RuntimeError(
            "The Terra-Aqua matching source changed after this worker "
            "started. Restart the background worker before submitting jobs."
        )

    return current_sha256
