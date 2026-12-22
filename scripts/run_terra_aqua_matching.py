
from __future__ import annotations

import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
from scipy.spatial import cKDTree

from scripts import matching_job_metadata
from scripts.matching_job_metadata import (
    MAX_MATCH_DATE_SPAN_DAYS,
    MAX_MATCH_INPUT_ROWS,
    MAX_SPATIAL_NEIGHBOR_PAIRS,
    ROW_COUNT_BATCH_SIZE,
    build_run_metadata,
    enforce_input_row_limit,
    parse_match_date_range,
    reserve_output_directory,
    verify_loaded_source,
)


INPUT_FILE = (
    ROOT
    / "datasets"
    / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

DEFAULT_OUTPUT_ROOT = (
    ROOT / "datasets" / "processed" / "diagnostics"
)

MAX_DISTANCE_KM = 10.0
MAX_TIME_MINUTES = 360

DISTANCE_THRESHOLDS_KM = [1, 2, 5, 10]
TIME_THRESHOLDS_MINUTES = [30, 60, 180, 360]

EARTH_RADIUS_KM = 6371.0088
MAX_BATCH_SIZE = 20_000

REQUIRED_COLUMNS = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_datetime_utc",
    "platform",
    "type_original",
    "confidence_original",
    "confidence_scale",
    "frp_original",
    "frp_valid",
    "daynight",
    "scan",
    "track",
    "source_file",
]


class JobCancelledError(Exception):
    """Raised when a worker requests cancellation."""


MATCHER_SOURCE_FILES = matching_job_metadata.matching_source_files(ROOT)
LOADED_MATCHER_SOURCE_SHA256 = matching_job_metadata.source_sha256(
    MATCHER_SOURCE_FILES
)


def ensure_current_matcher_source() -> str:
    """Ensure this process is running the source currently on disk."""

    return verify_loaded_source(
        MATCHER_SOURCE_FILES,
        LOADED_MATCHER_SOURCE_SHA256,
    )


def report_progress(
    callback: Callable[[int, str], None] | None,
    progress: int,
    message: str,
) -> None:
    if callback is not None:
        callback(progress, message)


def check_cancelled(
    cancellation_check: Callable[[], bool] | None,
) -> None:
    if cancellation_check is not None and cancellation_check():
        raise JobCancelledError("Matching job was cancelled.")


def build_date_filter(
    dataset: ds.Dataset,
    start_date: date,
    end_exclusive: date,
):
    """Build a date filter supporting common Arrow date column types."""

    field_type = dataset.schema.field("acquisition_date").type
    field = ds.field("acquisition_date")

    if pa.types.is_string(field_type) or pa.types.is_large_string(field_type):
        start_value = start_date.isoformat()
        end_value = end_exclusive.isoformat()

    elif pa.types.is_date(field_type):
        start_value = pa.scalar(start_date, type=field_type)
        end_value = pa.scalar(end_exclusive, type=field_type)

    elif pa.types.is_timestamp(field_type):
        start_datetime = datetime.combine(
            start_date,
            datetime.min.time(),
            tzinfo=timezone.utc,
        )
        end_datetime = datetime.combine(
            end_exclusive,
            datetime.min.time(),
            tzinfo=timezone.utc,
        )
        start_value = pa.scalar(start_datetime, type=field_type)
        end_value = pa.scalar(end_datetime, type=field_type)

    else:
        raise ValueError(
            "Unsupported acquisition_date type: "
            f"{field_type}. Please inspect the Parquet schema."
        )

    return (field >= start_value) & (field < end_value)


def haversine_km(
    lat1: np.ndarray,
    lon1: np.ndarray,
    lat2: np.ndarray,
    lon2: np.ndarray,
) -> np.ndarray:
    """Calculate great-circle distances between coordinate arrays."""

    lat1_rad = np.radians(lat1)
    lon1_rad = np.radians(lon1)
    lat2_rad = np.radians(lat2)
    lon2_rad = np.radians(lon2)

    delta_lat = lat2_rad - lat1_rad
    delta_lon = lon2_rad - lon1_rad

    a = (
        np.sin(delta_lat / 2.0) ** 2
        + np.cos(lat1_rad)
        * np.cos(lat2_rad)
        * np.sin(delta_lon / 2.0) ** 2
    )

    a = np.clip(a, 0.0, 1.0)

    return (
        2.0
        * EARTH_RADIUS_KM
        * np.arcsin(np.sqrt(a))
    )


def coordinates_to_xyz(
    latitudes: np.ndarray,
    longitudes: np.ndarray,
) -> np.ndarray:
    """Convert latitude/longitude to 3D unit-sphere coordinates."""

    lat_rad = np.radians(latitudes)
    lon_rad = np.radians(longitudes)

    x = np.cos(lat_rad) * np.cos(lon_rad)
    y = np.cos(lat_rad) * np.sin(lon_rad)
    z = np.sin(lat_rad)

    return np.column_stack((x, y, z))


def timestamps_to_nanoseconds(series: pd.Series) -> np.ndarray:
    """
    Convert timezone-aware timestamps to integer nanoseconds.

    Pandas 3 may preserve microsecond precision when reading Parquet.
    Explicit conversion prevents comparisons between microseconds
    and nanoseconds from silently eliminating valid candidates.
    """

    timestamps = pd.to_datetime(
        series,
        utc=True,
        errors="coerce",
    )

    return timestamps.dt.as_unit("ns").astype("int64").to_numpy()


def process_terra_aqua_matching(
    date_from: str,
    date_to: str,
    output_dir: str | Path | None = None,
    progress_callback: Callable[[int, str], None] | None = None,
    cancellation_check: Callable[[], bool] | None = None,
    batch_size: int = 20_000,
    defer_completion_marker: bool = False,
) -> dict:
    """
    Find exploratory Terra-Aqua spatial and temporal candidate pairs.

    date_from and date_to are inclusive YYYY-MM-DD dates.

    This identifies candidate relationships only. It does not confirm
    that two satellite observations represent the same physical fire.
    """

    start_date, final_date = parse_match_date_range(date_from, date_to)

    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero.")

    if batch_size > MAX_BATCH_SIZE:
        raise ValueError(
            f"batch_size cannot exceed {MAX_BATCH_SIZE:,}."
        )

    matcher_source_sha256 = ensure_current_matcher_source()

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Historical Parquet dataset not found: {INPUT_FILE}"
        )

    dataset_stat_before = INPUT_FILE.stat()
    end_exclusive = final_date + timedelta(days=1)

    # One-day buffer on both sides allows nearby observations
    # around the requested period to be considered.
    scan_start = start_date - timedelta(days=1)
    scan_end = end_exclusive + timedelta(days=1)

    if output_dir is None:
        output_path = (
            DEFAULT_OUTPUT_ROOT
            / f"terra_aqua_matching_{date_from}_{date_to}"
        )
    else:
        output_path = Path(output_dir)

    if output_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing matching output directory: {output_path}"
        )

    output_path, incomplete_marker = reserve_output_directory(output_path)

    candidate_file = output_path / "candidate_pairs.csv"
    sensitivity_file = output_path / "sensitivity_summary.csv"
    candidate_work_file = output_path / "candidate_pairs.csv.partial"
    sensitivity_work_file = output_path / "sensitivity_summary.csv.partial"

    report_progress(progress_callback, 2, "Opening historical dataset.")
    check_cancelled(cancellation_check)

    dataset = ds.dataset(INPUT_FILE, format="parquet")

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in dataset.schema.names
    ]

    if missing_columns:
        raise ValueError(
            "The historical Parquet dataset is missing required columns: "
            + ", ".join(missing_columns)
        )

    date_filter = build_date_filter(
        dataset,
        scan_start,
        scan_end,
    )
    platform_filter = ds.field("platform").isin(["Terra", "Aqua"])
    input_filter = date_filter & platform_filter

    report_progress(
        progress_callback,
        5,
        "Counting Terra and Aqua observations in the bounded date window.",
    )

    filtered_input_row_count = enforce_input_row_limit(
        dataset.count_rows(
            filter=input_filter,
            batch_size=ROW_COUNT_BATCH_SIZE,
            batch_readahead=1,
            fragment_readahead=1,
            use_threads=False,
        )
    )

    check_cancelled(cancellation_check)

    report_progress(
        progress_callback,
        8,
        f"Reading {filtered_input_row_count:,} bounded Terra/Aqua rows.",
    )

    table = dataset.to_table(
        columns=REQUIRED_COLUMNS,
        filter=input_filter,
    )

    check_cancelled(cancellation_check)

    if table.num_rows != filtered_input_row_count:
        raise RuntimeError(
            "The dataset row count changed between the safety check and read."
        )

    dataset_stat = INPUT_FILE.stat()
    if (
        dataset_stat.st_size != dataset_stat_before.st_size
        or dataset_stat.st_mtime_ns != dataset_stat_before.st_mtime_ns
    ):
        raise RuntimeError(
            "The historical dataset changed while the matching job was reading it."
        )

    if table.num_rows == 0:
        raise ValueError(
            "No observations were found in the requested date window."
        )

    report_progress(
        progress_callback,
        15,
        f"Loaded {table.num_rows:,} observations. Preparing sensor records.",
    )

    data = table.to_pandas()

    # Retain only the two sensors used in this pilot and FIRMS type 0.
    data = data[
        data["platform"].isin(["Terra", "Aqua"])
    ].copy()

    data["type_original"] = pd.to_numeric(
        data["type_original"],
        errors="coerce",
    )

    data = data[data["type_original"] == 0].copy()
    type_zero_row_count = len(data)

    data["latitude"] = pd.to_numeric(
        data["latitude"],
        errors="coerce",
    )
    data["longitude"] = pd.to_numeric(
        data["longitude"],
        errors="coerce",
    )

    data["timestamp"] = pd.to_datetime(
        data["acquisition_datetime_utc"],
        utc=True,
        errors="coerce",
    )

    data = data.dropna(
        subset=["latitude", "longitude", "timestamp"]
    )

    data = data[
        data["latitude"].between(-90, 90)
        & data["longitude"].between(-180, 180)
    ].copy()

    data = data.reset_index(drop=True)
    valid_observation_row_count = len(data)

    terra = data[data["platform"] == "Terra"].copy()
    aqua = data[data["platform"] == "Aqua"].copy()

    if terra.empty or aqua.empty:
        raise ValueError(
            "Both Terra and Aqua type-0 observations are required "
            "in the selected date window. "
            f"Found Terra={len(terra):,}, Aqua={len(aqua):,}."
        )

    terra = terra.reset_index(drop=True)
    aqua = aqua.reset_index(drop=True)

    report_progress(
        progress_callback,
        25,
        (
            f"Prepared {len(terra):,} Terra and "
            f"{len(aqua):,} Aqua observations."
        ),
    )

    check_cancelled(cancellation_check)

    aqua_lat = aqua["latitude"].to_numpy(dtype=np.float64)
    aqua_lon = aqua["longitude"].to_numpy(dtype=np.float64)
    terra_lat = terra["latitude"].to_numpy(dtype=np.float64)
    terra_lon = terra["longitude"].to_numpy(dtype=np.float64)

    aqua_xyz = coordinates_to_xyz(aqua_lat, aqua_lon)
    terra_xyz = coordinates_to_xyz(terra_lat, terra_lon)

    tree = cKDTree(aqua_xyz)

    # Convert the 10 km surface distance to a unit-sphere chord distance.
    angular_radius = MAX_DISTANCE_KM / EARTH_RADIUS_KM
    chord_radius = 2.0 * math.sin(angular_radius / 2.0)

    # IMPORTANT: explicitly convert both timestamp arrays to nanoseconds.
    aqua_times = timestamps_to_nanoseconds(aqua["timestamp"])
    terra_times = timestamps_to_nanoseconds(terra["timestamp"])

    requested_start = pd.Timestamp(
        start_date,
        tz="UTC",
    ).value

    requested_end = pd.Timestamp(
        end_exclusive,
        tz="UTC",
    ).value

    max_time_ns = MAX_TIME_MINUTES * 60 * 1_000_000_000

    sensitivity_counts = {
        (distance, minutes): 0
        for distance in DISTANCE_THRESHOLDS_KM
        for minutes in TIME_THRESHOLDS_MINUTES
    }

    total_candidate_pairs = 0
    spatial_neighbor_pairs = 0
    within_distance_pairs = 0
    within_distance_and_time_pairs = 0
    within_requested_period_pairs = 0
    total_batches = math.ceil(len(terra) / batch_size)

    report_progress(
        progress_callback,
        30,
        "Building spatial index and starting batched matching.",
    )

    output_columns = [
        "terra_id",
        "aqua_id",
        "terra_date_utc",
        "aqua_date_utc",
        "terra_latitude",
        "terra_longitude",
        "aqua_latitude",
        "aqua_longitude",
        "distance_km",
        "time_difference_minutes",
        "terra_frp_original",
        "aqua_frp_original",
        "terra_confidence_original",
        "aqua_confidence_original",
        "terra_confidence_scale",
        "aqua_confidence_scale",
        "terra_daynight",
        "aqua_daynight",
        "terra_source_file",
        "aqua_source_file",
    ]

    header_written = False

    for batch_number, batch_start in enumerate(
        range(0, len(terra), batch_size),
        start=1,
    ):
        check_cancelled(cancellation_check)

        batch_end = min(batch_start + batch_size, len(terra))

        batch_xyz = terra_xyz[batch_start:batch_end]

        neighbor_counts = tree.query_ball_point(
            batch_xyz,
            r=chord_radius,
            return_length=True,
        )
        batch_neighbor_count = int(np.sum(neighbor_counts, dtype=np.int64))
        if (
            spatial_neighbor_pairs + batch_neighbor_count
            > MAX_SPATIAL_NEIGHBOR_PAIRS
        ):
            raise ValueError(
                "The spatial index found more than "
                f"{MAX_SPATIAL_NEIGHBOR_PAIRS:,} nearby pairs. "
                "The job stopped before materializing an unbounded pair list; "
                "narrow the date range."
            )
        spatial_neighbor_pairs += batch_neighbor_count

        nearby_lists = tree.query_ball_point(
            batch_xyz,
            r=chord_radius,
        )

        terra_indices = []
        aqua_indices = []

        for local_index, nearby_aqua in enumerate(nearby_lists):
            if not nearby_aqua:
                continue

            terra_index = batch_start + local_index

            terra_indices.extend(
                [terra_index] * len(nearby_aqua)
            )
            aqua_indices.extend(nearby_aqua)

        if terra_indices:
            terra_indices_array = np.asarray(
                terra_indices,
                dtype=np.int64,
            )
            aqua_indices_array = np.asarray(
                aqua_indices,
                dtype=np.int64,
            )

            terra_batch_lat = terra_lat[terra_indices_array]
            terra_batch_lon = terra_lon[terra_indices_array]

            aqua_candidate_lat = aqua_lat[aqua_indices_array]
            aqua_candidate_lon = aqua_lon[aqua_indices_array]

            distances = haversine_km(
                terra_batch_lat,
                terra_batch_lon,
                aqua_candidate_lat,
                aqua_candidate_lon,
            )

            within_distance = distances <= MAX_DISTANCE_KM
            within_distance_pairs += int(
                np.count_nonzero(within_distance)
            )

            time_differences_ns = np.abs(
                terra_times[terra_indices_array]
                - aqua_times[aqua_indices_array]
            )

            time_differences = (
                time_differences_ns / 60_000_000_000
            )

            within_limits = (
                within_distance
                & (time_differences_ns <= max_time_ns)
            )
            within_distance_and_time_pairs += int(
                np.count_nonzero(within_limits)
            )

            terra_indices_array = terra_indices_array[within_limits]
            aqua_indices_array = aqua_indices_array[within_limits]
            distances = distances[within_limits]
            time_differences = time_differences[within_limits]

            if len(terra_indices_array):
                terra_candidate_times = terra_times[
                    terra_indices_array
                ]
                aqua_candidate_times = aqua_times[
                    aqua_indices_array
                ]

                # Include a candidate if either observation falls
                # inside the requested inclusive date range.
                in_requested_period = (
                    (
                        (terra_candidate_times >= requested_start)
                        & (terra_candidate_times < requested_end)
                    )
                    |
                    (
                        (aqua_candidate_times >= requested_start)
                        & (aqua_candidate_times < requested_end)
                    )
                )

                terra_indices_array = terra_indices_array[
                    in_requested_period
                ]
                aqua_indices_array = aqua_indices_array[
                    in_requested_period
                ]
                distances = distances[in_requested_period]
                time_differences = time_differences[
                    in_requested_period
                ]

            within_requested_period_pairs += len(terra_indices_array)

            if len(terra_indices_array):
                total_candidate_pairs += len(terra_indices_array)

                for distance_threshold in DISTANCE_THRESHOLDS_KM:
                    for time_threshold in TIME_THRESHOLDS_MINUTES:
                        matching = (
                            (distances <= distance_threshold)
                            & (time_differences <= time_threshold)
                        )

                        sensitivity_counts[
                            (distance_threshold, time_threshold)
                        ] += int(np.count_nonzero(matching))

                terra_rows = terra.iloc[
                    terra_indices_array
                ].reset_index(drop=True)

                aqua_rows = aqua.iloc[
                    aqua_indices_array
                ].reset_index(drop=True)

                result = pd.DataFrame(
                    {
                        "terra_id": terra_indices_array,
                        "aqua_id": aqua_indices_array,
                        "terra_date_utc": terra_rows["timestamp"],
                        "aqua_date_utc": aqua_rows["timestamp"],
                        "terra_latitude": terra_rows["latitude"],
                        "terra_longitude": terra_rows["longitude"],
                        "aqua_latitude": aqua_rows["latitude"],
                        "aqua_longitude": aqua_rows["longitude"],
                        "distance_km": distances,
                        "time_difference_minutes": time_differences,
                        "terra_frp_original": terra_rows["frp_original"],
                        "aqua_frp_original": aqua_rows["frp_original"],
                        "terra_confidence_original": (
                            terra_rows["confidence_original"]
                        ),
                        "aqua_confidence_original": (
                            aqua_rows["confidence_original"]
                        ),
                        "terra_confidence_scale": (
                            terra_rows["confidence_scale"]
                        ),
                        "aqua_confidence_scale": (
                            aqua_rows["confidence_scale"]
                        ),
                        "terra_daynight": terra_rows["daynight"],
                        "aqua_daynight": aqua_rows["daynight"],
                        "terra_source_file": terra_rows["source_file"],
                        "aqua_source_file": aqua_rows["source_file"],
                    },
                    columns=output_columns,
                )

                result.to_csv(
                    candidate_work_file,
                    mode="a",
                    index=False,
                    header=not header_written,
                )

                header_written = True

        progress = 30 + int(
            (batch_number / total_batches) * 60
        )

        report_progress(
            progress_callback,
            progress,
            (
                f"Processed Terra batch {batch_number}/{total_batches}. "
                f"Candidate pairs so far: {total_candidate_pairs:,}."
            ),
        )

    sensitivity_rows = []

    for (distance, minutes), count in sensitivity_counts.items():
        sensitivity_rows.append(
            {
                "maximum_distance_km": distance,
                "maximum_time_difference_minutes": minutes,
                "candidate_pair_count": count,
            }
        )

    sensitivity = pd.DataFrame(sensitivity_rows)

    if not header_written:
        pd.DataFrame(columns=output_columns).to_csv(
            candidate_work_file,
            index=False,
        )

    sensitivity.to_csv(
        sensitivity_work_file,
        index=False,
    )

    check_cancelled(cancellation_check)
    ensure_current_matcher_source()

    run_metadata = build_run_metadata(
        date_from=date_from,
        date_to=date_to,
        algorithm_source_sha256=matcher_source_sha256,
        algorithm_source_files=MATCHER_SOURCE_FILES,
        input_dataset_path=str(INPUT_FILE.relative_to(ROOT)),
        input_dataset_size_bytes=dataset_stat.st_size,
        input_dataset_modified_at_utc=datetime.fromtimestamp(
            dataset_stat.st_mtime,
            tz=timezone.utc,
        ).isoformat(),
        thresholds={
            "maximum_distance_km": MAX_DISTANCE_KM,
            "maximum_time_difference_minutes": MAX_TIME_MINUTES,
            "sensitivity_distance_km": DISTANCE_THRESHOLDS_KM,
            "sensitivity_time_difference_minutes": TIME_THRESHOLDS_MINUTES,
        },
        resource_limits={
            "maximum_requested_date_span_days": MAX_MATCH_DATE_SPAN_DAYS,
            "maximum_input_rows": MAX_MATCH_INPUT_ROWS,
            "maximum_spatial_neighbor_pairs": MAX_SPATIAL_NEIGHBOR_PAIRS,
            "row_count_batch_size": ROW_COUNT_BATCH_SIZE,
            "row_count_batch_readahead": 1,
            "row_count_fragment_readahead": 1,
        },
    )

    report_progress(
        progress_callback,
        99,
        "Publishing complete Terra-Aqua candidate outputs.",
    )

    sensitivity_work_file.rename(sensitivity_file)
    candidate_work_file.rename(candidate_file)
    if not defer_completion_marker:
        incomplete_marker.unlink()

    return {
        "status": "completed",
        "outcome": (
            "zero_candidates"
            if total_candidate_pairs == 0
            else "candidate_pairs_found"
        ),
        **run_metadata,
        "filtering_stage_diagnostics": {
            "date_and_sensor_rows": int(filtered_input_row_count),
            "type_0_rows": int(type_zero_row_count),
            "valid_coordinate_timestamp_rows": int(
                valid_observation_row_count
            ),
            "terra_observations": int(len(terra)),
            "aqua_observations": int(len(aqua)),
            "spatial_neighbor_pairs": int(spatial_neighbor_pairs),
            "within_maximum_distance_pairs": int(within_distance_pairs),
            "within_distance_and_time_pairs": int(
                within_distance_and_time_pairs
            ),
            "within_requested_date_range_pairs": int(
                within_requested_period_pairs
            ),
        },
        "terra_observations": int(len(terra)),
        "aqua_observations": int(len(aqua)),
        "candidate_pair_count": int(total_candidate_pairs),
        "candidate_file": str(candidate_file),
        "sensitivity_file": str(sensitivity_file),
        "output_directory": str(output_path),
        "method_note": (
            "Exploratory spatial-temporal candidate pairs only; "
            "not confirmed individual fire matches. Source FRP values are "
            "preserved and are not harmonized."
        ),
    }


if __name__ == "__main__":
    # Standalone pilot run for January 2019.
    # The background worker will call the function above directly.
    result = process_terra_aqua_matching(
        date_from="2019-01-01",
        date_to="2019-01-31",
        progress_callback=lambda progress, message: print(
            f"[{progress:3d}%] {message}"
        ),
    )

    print("\nRESULT")
    for key, value in result.items():
        print(f"{key}: {value}")
