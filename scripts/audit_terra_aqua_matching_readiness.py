
from pathlib import Path
from collections import defaultdict
import csv
import time

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]

PARQUET_PATH = (
    ROOT / "datasets" / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

OUTPUT_DIR = (
    ROOT / "datasets" / "processed" / "diagnostics"
)

PLATFORMS = ["MODIS_TERRA", "MODIS_AQUA"]
MONTHS = list(range(1, 13))
SAMPLE_DAY = 15
BATCH_SIZE = 200_000

COLUMNS = [
    "acquisition_date",
    "platform",
    "acquisition_datetime_utc",
    "longitude",
]


def normalize_platform(value):
    if value is None:
        return None

    value = str(value).strip().upper()
    value = value.replace("-", "_").replace(" ", "_")

    if "TERRA" in value:
        return "MODIS_TERRA"
    if "AQUA" in value:
        return "MODIS_AQUA"

    return None


def clock_string(minutes):
    if minutes is None:
        return ""

    minutes = int(round(float(minutes))) % 1440
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}"


def main():
    started = time.time()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not PARQUET_PATH.exists():
        raise FileNotFoundError(PARQUET_PATH)

    parquet = pq.ParquetFile(PARQUET_PATH)

    missing = [
        name for name in COLUMNS
        if name not in parquet.schema_arrow.names
    ]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    sample_dates = [
        np.datetime64(
            f"{year}-{month:02d}-{SAMPLE_DAY:02d}", "D"
        )
        for year in range(2006, 2026)
        for month in MONTHS
    ]

    sample_date_strings = [str(d) for d in sample_dates]
    sample_date_set = set(sample_date_strings)

    groups = {
        (date, platform): []
        for date in sample_date_strings
        for platform in PLATFORMS
    }

    counts = {
        (date, platform): 0
        for date in sample_date_strings
        for platform in PLATFORMS
    }

    total_scanned = 0
    modis_sample_rows = 0

    print("=" * 65)
    print("FIRETRACE TERRA-AQUA LOCAL SOLAR TIME AUDIT")
    print("=" * 65)
    print("Period: 2006-2025")
    print(f"Sample dates: {len(sample_dates)}")
    print("Months: January, April, July, October")
    print(f"Input rows: {parquet.metadata.num_rows:,}")

    for batch in parquet.iter_batches(
        batch_size=BATCH_SIZE,
        columns=COLUMNS,
    ):
        total_scanned += batch.num_rows

        date_days = (
            batch.column(0)
            .cast(pa.int32())
            .to_numpy(zero_copy_only=False)
        )
        dates = date_days.astype("datetime64[D]")

        date_mask = np.isin(dates, sample_dates)
        if not np.any(date_mask):
            continue

        positions = np.flatnonzero(date_mask)

        selected_dates = np.datetime_as_string(
            dates[date_mask], unit="D"
        )

        platforms = batch.column(1).to_pylist()

        timestamps = (
            batch.column(2)
            .cast(pa.int64())
            .to_numpy(zero_copy_only=False)
        )[date_mask]

        longitudes = (
            batch.column(3)
            .to_numpy(zero_copy_only=False)
        )[date_mask]

        # Approximate apparent local solar time:
        # UTC + longitude correction + equation of time.
        selected_day_dates = dates[date_mask]
        day_of_year = (
            selected_day_dates
            - selected_day_dates.astype("datetime64[Y]")
        ).astype("timedelta64[D]").astype(int) + 1

        B = np.deg2rad(
            (360.0 / 365.0) * (day_of_year - 81)
        )

        equation_of_time = (
            9.87 * np.sin(2 * B)
            - 7.53 * np.cos(B)
            - 1.5 * np.sin(B)
        )

        utc_minutes = (
            (timestamps // 60_000_000) % 1440
        ).astype(np.float64)

        local_solar_minutes = (
            utc_minutes
            + longitudes * 4.0
            + equation_of_time
        ) % 1440

        for local_index, original_position in enumerate(positions):
            platform = normalize_platform(
                platforms[int(original_position)]
            )

            if platform not in PLATFORMS:
                continue

            date_string = str(selected_dates[local_index])
            key = (date_string, platform)

            counts[key] += 1
            groups[key].append(
                float(local_solar_minutes[local_index])
            )
            modis_sample_rows += 1

        if total_scanned % 20_000_000 < BATCH_SIZE:
            elapsed = (time.time() - started) / 60
            print(
                f"Scanned {total_scanned:,} rows | "
                f"Terra/Aqua sample rows: {modis_sample_rows:,} | "
                f"Elapsed: {elapsed:.1f} min"
            )

    # Date-level report
    date_rows = []

    for date_string in sample_date_strings:
        for platform in PLATFORMS:
            key = (date_string, platform)
            values = np.asarray(groups[key], dtype=np.float64)

            if len(values):
                q25, median, q75 = np.quantile(
                    values, [0.25, 0.50, 0.75]
                )
            else:
                q25 = median = q75 = None

            date_rows.append({
                "date_utc": date_string,
                "platform": platform,
                "observations": counts[key],
                "q25_local_solar_time": clock_string(q25),
                "median_local_solar_time": clock_string(median),
                "q75_local_solar_time": clock_string(q75),
            })

    date_output = (
        OUTPUT_DIR
        / "terra_aqua_local_solar_time_sample_2006_2025.csv"
    )

    with date_output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file, fieldnames=list(date_rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(date_rows)

    # Year-level summary
    yearly_values = defaultdict(list)
    yearly_counts = defaultdict(int)
    yearly_days = defaultdict(int)

    for date_string in sample_date_strings:
        year = int(date_string[:4])

        for platform in PLATFORMS:
            key = (date_string, platform)
            yearly_key = (year, platform)

            yearly_counts[yearly_key] += counts[key]

            if counts[key] > 0:
                yearly_days[yearly_key] += 1

            yearly_values[yearly_key].extend(groups[key])

    yearly_rows = []

    for year in range(2006, 2026):
        for platform in PLATFORMS:
            key = (year, platform)
            values = np.asarray(
                yearly_values[key], dtype=np.float64
            )

            if len(values):
                q25, median, q75 = np.quantile(
                    values, [0.25, 0.50, 0.75]
                )
            else:
                q25 = median = q75 = None

            yearly_rows.append({
                "year": year,
                "platform": platform,
                "sample_dates": len(MONTHS),
                "sample_dates_with_data": yearly_days[key],
                "observations": yearly_counts[key],
                "q25_local_solar_time": clock_string(q25),
                "median_local_solar_time": clock_string(median),
                "q75_local_solar_time": clock_string(q75),
            })

    yearly_output = (
        OUTPUT_DIR
        / "terra_aqua_local_solar_time_yearly_2006_2025.csv"
    )

    with yearly_output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file, fieldnames=list(yearly_rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(yearly_rows)

    both_days = sum(
        counts[(date, "MODIS_TERRA")] > 0
        and counts[(date, "MODIS_AQUA")] > 0
        for date in sample_date_strings
    )

    print("\nAUDIT COMPLETED")
    print("-" * 65)
    print(f"Total Parquet rows scanned: {total_scanned:,}")
    print(f"Terra/Aqua sample observations: {modis_sample_rows:,}")
    print(f"Terra/Aqua sample dates with both: {both_days}/{len(sample_dates)}")
    print(f"Terra sample observations: {sum(counts[(d, 'MODIS_TERRA')] for d in sample_date_strings):,}")
    print(f"Aqua sample observations: {sum(counts[(d, 'MODIS_AQUA')] for d in sample_date_strings):,}")

    print("\nREPORTS:")
    print(date_output)
    print(yearly_output)

    print(
        "\nNOTE: Local solar time is an approximation. "
        "It is not a substitute for matching actual UTC timestamps."
    )


if __name__ == "__main__":
    main()
