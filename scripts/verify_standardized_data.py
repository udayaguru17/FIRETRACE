
from pathlib import Path
import sys

import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]

DATA_FILE = (
    ROOT
    / "datasets"
    / "processed"
    / "fire_observations_global_2026-09-15_to_2026-11-14.parquet"
)

EXPECTED_ROWS = 4_102_423

EXPECTED_SENSOR_COUNTS = {
    "MODIS": 615_525,
    "VIIRS": 3_486_898,
}

REQUIRED_COLUMNS = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_time_utc",
    "acquisition_datetime_utc",
    "sensor",
    "platform",
    "confidence_original",
    "confidence_scale",
    "frp_original",
    "frp_valid",
    "daynight",
    "source_file",
]


def main():
    print("FIRETRACE PARQUET VERIFICATION")
    print("=" * 60)

    if not DATA_FILE.is_file():
        print(f"ERROR: Dataset not found: {DATA_FILE}")
        sys.exit(1)

    parquet = pq.ParquetFile(DATA_FILE)
    schema = parquet.schema_arrow

    print(f"File: {DATA_FILE.name}")
    print(f"Size: {DATA_FILE.stat().st_size / (1024 ** 2):.2f} MB")
    print(f"Row groups: {parquet.num_row_groups}")

    print("\n1. SCHEMA CHECK")
    print("-" * 40)

    actual_columns = schema.names
    missing_columns = sorted(
        set(REQUIRED_COLUMNS) - set(actual_columns)
    )

    if missing_columns:
        print(f"FAIL: Missing columns: {missing_columns}")
        sys.exit(1)

    print(f"PASS: All {len(REQUIRED_COLUMNS)} required columns exist")
    print(f"Total columns: {len(actual_columns)}")

    timestamp_type = schema.field(
        "acquisition_datetime_utc"
    ).type

    timezone = getattr(timestamp_type, "tz", None)

    print(f"Timestamp type: {timestamp_type}")
    print(f"Timestamp timezone: {timezone}")

    if timezone != "UTC":
        print("FAIL: Timestamp is not timezone-aware UTC")
        sys.exit(1)

    print("PASS: Acquisition timestamps use UTC")

    print("\n2. ROW COUNT CHECK")
    print("-" * 40)

    actual_rows = parquet.metadata.num_rows

    print(f"Expected rows: {EXPECTED_ROWS:,}")
    print(f"Actual rows:   {actual_rows:,}")

    if actual_rows != EXPECTED_ROWS:
        print("FAIL: Row count mismatch")
        sys.exit(1)

    print("PASS: Row count matches")

    print("\n3. DATA QUALITY CHECKS")
    print("-" * 40)

    sensor_counts = {}
    platform_counts = {}
    confidence_scales = {}
    null_counts = {column: 0 for column in REQUIRED_COLUMNS}
    invalid_frp_count = 0
    total_rows = 0
    min_date = None
    max_date = None

    columns_to_read = list(dict.fromkeys(
        REQUIRED_COLUMNS + ["platform"]
    ))

    for batch in parquet.iter_batches(
        batch_size=100_000,
        columns=columns_to_read,
    ):
        frame = batch.to_pandas()
        rows = len(frame)
        total_rows += rows

        for column in REQUIRED_COLUMNS:
            null_counts[column] += int(
                frame[column].isna().sum()
            )

        for value, count in frame["sensor"].value_counts().items():
            sensor_counts[value] = (
                sensor_counts.get(value, 0) + int(count)
            )

        for value, count in frame["platform"].value_counts().items():
            platform_counts[value] = (
                platform_counts.get(value, 0) + int(count)
            )

        for value, count in frame["confidence_scale"].value_counts().items():
            confidence_scales[value] = (
                confidence_scales.get(value, 0) + int(count)
            )

        invalid_frp_count += int(
            (~frame["frp_valid"]).sum()
        )

        batch_min = frame["acquisition_date"].min()
        batch_max = frame["acquisition_date"].max()

        if min_date is None or batch_min < min_date:
            min_date = batch_min

        if max_date is None or batch_max > max_date:
            max_date = batch_max

    print(f"Rows scanned: {total_rows:,}")

    print("\nSensor counts:")
    for sensor, count in sorted(sensor_counts.items()):
        print(f"  {sensor}: {count:,}")

    if sensor_counts != EXPECTED_SENSOR_COUNTS:
        print("FAIL: Sensor counts do not match expected values")
        sys.exit(1)

    print("PASS: Sensor counts match")

    print("\nPlatform counts:")
    for platform, count in sorted(platform_counts.items()):
        print(f"  {platform}: {count:,}")

    print("\nConfidence scales:")
    for scale, count in sorted(confidence_scales.items()):
        print(f"  {scale}: {count:,}")

    print(f"\nAcquisition date range: {min_date} to {max_date}")

    print(f"\nInvalid FRP records: {invalid_frp_count}")

    if invalid_frp_count != 3:
        print(
            "WARNING: Invalid FRP count differs from the "
            "previous source audit. Investigate before analysis."
        )

    print("\nNull counts in required fields:")

    for column, count in null_counts.items():
        print(f"  {column}: {count:,}")

    null_required = {
        column: count
        for column, count in null_counts.items()
        if count > 0
    }

    if null_required:
        print("FAIL: Required fields contain null values")
        sys.exit(1)

    print("PASS: Required fields contain no null values")

    print("\n" + "=" * 60)
    print("PARQUET VERIFICATION COMPLETED")
    print("=" * 60)
    print("Dataset is ready for the next validation stage.")


if __name__ == "__main__":
    main()
