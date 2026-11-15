from pathlib import Path
from collections import Counter
import json

import pandas as pd
import pyarrow.dataset as ds

SOURCE = Path("datasets/processed/fire_observations_historical_2006_2025.parquet")
REPORT = Path("datasets/processed/diagnostics/historical_parquet_integrity_report.json")

if not SOURCE.exists():
    raise SystemExit(f"ERROR: File not found: {SOURCE}")

dataset = ds.dataset(SOURCE, format="parquet")

columns = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_time_utc",
    "acquisition_datetime_utc",
    "sensor",
    "platform",
    "frp_original",
    "frp_valid",
]

required_columns = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_time_utc",
    "acquisition_datetime_utc",
    "sensor",
    "platform",
]

stats = {
    "rows_scanned": 0,
    "null_required_values": Counter(),
    "invalid_coordinates": 0,
    "invalid_dates": 0,
    "timestamp_mismatches": 0,
    "negative_frp": 0,
    "frp_valid_mismatches": 0,
    "sensor_counts": Counter(),
    "platform_counts": Counter(),
    "year_counts": Counter(),
    "date_min": None,
    "date_max": None,
}

print("Starting full historical Parquet integrity scan...")
print("This scans the complete file in batches.")
print("Please let it finish.\n")

scanner = dataset.scanner(
    columns=columns,
    batch_size=25_000,
    use_threads=False,
)

for batch_number, batch in enumerate(scanner.to_batches(), start=1):
    df = batch.to_pandas()
    stats["rows_scanned"] += len(df)

    for col in required_columns:
        stats["null_required_values"][col] += int(df[col].isna().sum())

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")

    bad_coordinates = (
        lat.isna()
        | lon.isna()
        | ~lat.between(-90, 90)
        | ~lon.between(-180, 180)
    )
    stats["invalid_coordinates"] += int(bad_coordinates.sum())

    dates = pd.to_datetime(df["acquisition_date"], errors="coerce")
    times = df["acquisition_time_utc"].astype("string")

    expected_timestamp = pd.to_datetime(
        dates.dt.strftime("%Y-%m-%d").astype("string")
        + " "
        + times,
        format="%Y-%m-%d %H:%M",
        utc=True,
        errors="coerce",
    )

    actual_timestamp = pd.to_datetime(
        df["acquisition_datetime_utc"],
        utc=True,
        errors="coerce",
    )

    bad_dates = dates.isna() | expected_timestamp.isna()
    mismatches = (
        bad_dates
        | actual_timestamp.isna()
        | (expected_timestamp != actual_timestamp)
    )

    stats["invalid_dates"] += int(bad_dates.sum())
    stats["timestamp_mismatches"] += int(mismatches.sum())

    frp = pd.to_numeric(df["frp_original"], errors="coerce")
    expected_frp_valid = frp.notna() & (frp >= 0)

    stats["negative_frp"] += int((frp < 0).sum())
    stats["frp_valid_mismatches"] += int(
        (df["frp_valid"].fillna(False) != expected_frp_valid).sum()
    )

    stats["sensor_counts"].update(
        df["sensor"].value_counts(dropna=False).to_dict()
    )
    stats["platform_counts"].update(
        df["platform"].value_counts(dropna=False).to_dict()
    )

    years = dates.dt.year
    stats["year_counts"].update(
        years.value_counts(dropna=False).to_dict()
    )

    valid_dates = dates.dropna()
    if not valid_dates.empty:
        batch_min = str(valid_dates.min().date())
        batch_max = str(valid_dates.max().date())

        if stats["date_min"] is None or batch_min < stats["date_min"]:
            stats["date_min"] = batch_min

        if stats["date_max"] is None or batch_max > stats["date_max"]:
            stats["date_max"] = batch_max

    if batch_number % 100 == 0:
        print(
            f"Scanned {stats['rows_scanned']:,} rows "
            f"across {batch_number:,} batches..."
        )

print("\nFULL SCAN COMPLETED")

report = {
    "source": str(SOURCE),
    "rows_scanned": stats["rows_scanned"],
    "date_min": stats["date_min"],
    "date_max": stats["date_max"],
    "null_required_values": dict(stats["null_required_values"]),
    "invalid_coordinates": stats["invalid_coordinates"],
    "invalid_dates": stats["invalid_dates"],
    "timestamp_mismatches": stats["timestamp_mismatches"],
    "negative_frp": stats["negative_frp"],
    "frp_valid_mismatches": stats["frp_valid_mismatches"],
    "sensor_counts": dict(stats["sensor_counts"]),
    "platform_counts": dict(stats["platform_counts"]),
    "year_counts": {
        str(k): int(v)
        for k, v in sorted(stats["year_counts"].items(), key=lambda x: str(x[0]))
    },
}

REPORT.parent.mkdir(parents=True, exist_ok=True)
REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")

print("\n========== INTEGRITY RESULTS ==========")
print("ROWS SCANNED:", f"{stats['rows_scanned']:,}")
print("DATE RANGE:", stats["date_min"], "to", stats["date_max"])
print("INVALID COORDINATES:", stats["invalid_coordinates"])
print("INVALID DATES:", stats["invalid_dates"])
print("TIMESTAMP MISMATCHES:", stats["timestamp_mismatches"])
print("NEGATIVE FRP:", stats["negative_frp"])
print("FRP VALIDITY MISMATCHES:", stats["frp_valid_mismatches"])

print("\nMISSING REQUIRED VALUES:")
for key, value in stats["null_required_values"].items():
    print(f"  {key}: {value:,}")

print("\nSENSOR COUNTS:")
for key, value in stats["sensor_counts"].items():
    print(f"  {key}: {value:,}")

print("\nPLATFORM COUNTS:")
for key, value in stats["platform_counts"].items():
    print(f"  {key}: {value:,}")

print("\nYEARLY COUNTS:")
for key, value in sorted(stats["year_counts"].items(), key=lambda x: str(x[0])):
    print(f"  {key}: {value:,}")

print("\nREPORT SAVED:", REPORT)

checks_passed = (
    stats["rows_scanned"] == 527_402_907
    and sum(stats["null_required_values"].values()) == 0
    and stats["invalid_coordinates"] == 0
    and stats["invalid_dates"] == 0
    and stats["timestamp_mismatches"] == 0
    and stats["frp_valid_mismatches"] == 0
)

print("\nOVERALL RESULT:", "PASS" if checks_passed else "REVIEW REQUIRED")
