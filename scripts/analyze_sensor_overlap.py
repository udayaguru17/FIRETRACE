
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "datasets"
    / "processed"
    / "fire_observations_global_2026-09-15_to_2026-11-14.parquet"
)

OUTPUT_DIR = ROOT / "datasets" / "processed" / "diagnostics"

LATITUDE_BINS = [-90, -60, -30, 0, 30, 60, 90]

LATITUDE_LABELS = [
    "60S_to_90S",
    "30S_to_60S",
    "0_to_30S",
    "0_to_30N",
    "30N_to_60N",
    "60N_to_90N",
]


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    daily_parts = []
    hourly_parts = []
    latitude_parts = []

    parquet = pq.ParquetFile(INPUT_FILE)

    print("FIRETRACE SENSOR OVERLAP ANALYSIS")
    print("=" * 60)
    print(f"Input: {INPUT_FILE.name}")

    for batch in parquet.iter_batches(
        batch_size=100_000,
        columns=[
            "sensor",
            "acquisition_date",
            "acquisition_datetime_utc",
            "latitude",
        ],
    ):
        frame = batch.to_pandas()

        # Daily detection counts
        daily = (
            frame.groupby(
                ["acquisition_date", "sensor"],
                observed=True,
            )
            .size()
            .unstack(fill_value=0)
        )

        daily_parts.append(daily)

        # Acquisition hour distribution
        hours = frame["acquisition_datetime_utc"].dt.hour

        hourly = (
            pd.DataFrame({
                "sensor": frame["sensor"],
                "hour_utc": hours,
            })
            .groupby(["sensor", "hour_utc"])
            .size()
        )

        hourly_parts.append(hourly)

        # Detection distribution by latitude band
        latitude_band = pd.cut(
            frame["latitude"],
            bins=LATITUDE_BINS,
            labels=LATITUDE_LABELS,
            right=True,
            include_lowest=True,
        )

        latitude_summary = (
            pd.DataFrame({
                "sensor": frame["sensor"],
                "latitude_band": latitude_band,
            })
            .groupby(
                ["sensor", "latitude_band"],
                observed=False,
            )
            .size()
        )

        latitude_parts.append(latitude_summary)

    # Combine batch-level summaries
    daily_summary = (
        pd.concat(daily_parts)
        .groupby(level=0)
        .sum()
        .sort_index()
    )

    for sensor in ["MODIS", "VIIRS"]:
        if sensor not in daily_summary.columns:
            daily_summary[sensor] = 0

    daily_summary = daily_summary[["MODIS", "VIIRS"]]

    daily_summary["TOTAL"] = (
        daily_summary["MODIS"] + daily_summary["VIIRS"]
    )

    daily_summary["BOTH_SENSORS_PRESENT"] = (
        (daily_summary["MODIS"] > 0)
        & (daily_summary["VIIRS"] > 0)
    )

    daily_output = OUTPUT_DIR / "daily_sensor_overlap.csv"
    daily_summary.to_csv(daily_output)

    hourly_summary = (
        pd.concat(hourly_parts)
        .groupby(level=[0, 1])
        .sum()
        .unstack(fill_value=0)
        .reindex(
            index=["MODIS", "VIIRS"],
            columns=range(24),
            fill_value=0,
        )
    )

    hourly_output = OUTPUT_DIR / "hourly_sensor_distribution.csv"
    hourly_summary.to_csv(hourly_output)

    latitude_summary = (
        pd.concat(latitude_parts)
        .groupby(level=[0, 1])
        .sum()
        .unstack(fill_value=0)
        .reindex(
            index=["MODIS", "VIIRS"],
            columns=LATITUDE_LABELS,
            fill_value=0,
        )
    )

    latitude_output = (
        OUTPUT_DIR / "latitude_band_distribution.csv"
    )
    latitude_summary.to_csv(latitude_output)

    print("\n1. DAILY SENSOR OVERLAP")
    print("-" * 45)

    both_present = int(
        daily_summary["BOTH_SENSORS_PRESENT"].sum()
    )

    total_dates = len(daily_summary)

    print(f"Dates in dataset: {total_dates}")
    print(f"Dates with both sensors: {both_present}")
    print(f"Dates with MODIS: {(daily_summary['MODIS'] > 0).sum()}")
    print(f"Dates with VIIRS: {(daily_summary['VIIRS'] > 0).sum()}")

    print("\n2. TOTAL OBSERVATIONS")
    print("-" * 45)

    print(f"MODIS: {daily_summary['MODIS'].sum():,}")
    print(f"VIIRS: {daily_summary['VIIRS'].sum():,}")
    print(f"TOTAL: {daily_summary['TOTAL'].sum():,}")

    print("\n3. ACQUISITION HOUR DISTRIBUTION (UTC)")
    print("-" * 45)
    print(hourly_summary.to_string())

    print("\n4. LATITUDE BAND DISTRIBUTION")
    print("-" * 45)
    print(latitude_summary.to_string())

    print("\n5. DAILY DETECTION COUNT PREVIEW")
    print("-" * 45)
    print(daily_summary.head(10).to_string())

    print("\n6. OUTPUT FILES")
    print("-" * 45)
    print(daily_output)
    print(hourly_output)
    print(latitude_output)

    print("\n" + "=" * 60)
    print("OVERLAP ANALYSIS COMPLETED")
    print("=" * 60)

    print(
        "Reminder: These are detection distributions, "
        "not satellite observation coverage measurements."
    )


if __name__ == "__main__":
    main()
