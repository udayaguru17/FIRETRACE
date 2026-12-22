from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds


PROJECT_ROOT = Path(__file__).resolve().parents[1]

PARQUET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "diagnostics"
)

BATCH_SIZE = 200_000

PLATFORMS = [
    "Terra",
    "Aqua",
    "Suomi-NPP",
    "NOAA-20",
]


def main():
    if not PARQUET_PATH.is_file():
        raise FileNotFoundError(
            f"Historical dataset not found: {PARQUET_PATH}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("FIRETRACE SENSOR AVAILABILITY AUDIT")
    print("-----------------------------------")
    print("Dataset:", PARQUET_PATH)
    print("Batch size:", BATCH_SIZE)
    print("\nScanning historical observations...")

    dataset = ds.dataset(
        str(PARQUET_PATH),
        format="parquet",
    )

    scanner = dataset.scanner(
        columns=["acquisition_date", "platform"],
        batch_size=BATCH_SIZE,
        use_threads=True,
    )

    monthly_counts = {}
    rows_scanned = 0

    for batch_number, batch in enumerate(scanner.to_batches(), start=1):
        dates = batch.column("acquisition_date")

        years = pc.year(dates).to_numpy(zero_copy_only=False)
        months = pc.month(dates).to_numpy(zero_copy_only=False)
        platforms = batch.column("platform").to_pylist()

        frame = pd.DataFrame({
            "year": years,
            "month": months,
            "platform": platforms,
        })

        grouped = (
            frame.groupby(["year", "month", "platform"])
            .size()
        )

        for key, count in grouped.items():
            key = (
                int(key[0]),
                int(key[1]),
                str(key[2]),
            )
            monthly_counts[key] = (
                monthly_counts.get(key, 0) + int(count)
            )

        rows_scanned += len(batch)

        if batch_number % 100 == 0:
            print(
                f"Processed {rows_scanned:,} observations..."
            )

    print("\nScan complete.")
    print("Total rows scanned:", f"{rows_scanned:,}")

    # Build a complete 2006-2025 monthly calendar.
    months = pd.period_range(
        "2006-01",
        "2025-12",
        freq="M",
    )

    complete_index = pd.MultiIndex.from_product(
        [
            months,
            PLATFORMS,
        ],
        names=["month", "platform"],
    )

    records = []

    for (year, month, platform), count in monthly_counts.items():
        records.append({
            "month": pd.Period(
                year=int(year),
                month=int(month),
                freq="M",
            ),
            "platform": platform,
            "observation_count": count,
        })

    observed = pd.DataFrame(records)

    if observed.empty:
        raise RuntimeError("No observations were found.")

    observed = observed.set_index(
        ["month", "platform"]
    )

    monthly = (
        observed.reindex(complete_index)
        .fillna({"observation_count": 0})
        .reset_index()
    )

    monthly["year"] = monthly["month"].dt.year
    monthly["month_number"] = monthly["month"].dt.month
    monthly["records_present"] = (
        monthly["observation_count"] > 0
    )

    monthly["month"] = monthly["month"].astype(str)

    monthly["observation_count"] = (
        monthly["observation_count"].astype("int64")
    )

    monthly = monthly[
        [
            "year",
            "month_number",
            "month",
            "platform",
            "observation_count",
            "records_present",
        ]
    ]

    monthly_path = (
        OUTPUT_DIR / "sensor_monthly_availability_2006_2025.csv"
    )

    monthly.to_csv(monthly_path, index=False)

    # Yearly counts are derived from the monthly report.
    yearly = (
        monthly.groupby(["year", "platform"], as_index=False)
        ["observation_count"]
        .sum()
    )

    yearly["records_present"] = (
        yearly["observation_count"] > 0
    )

    yearly_path = (
        OUTPUT_DIR / "sensor_yearly_availability_2006_2025.csv"
    )

    yearly.to_csv(yearly_path, index=False)

    # Compact platform totals.
    totals = (
        monthly.groupby("platform")["observation_count"]
        .sum()
        .reindex(PLATFORMS, fill_value=0)
    )

    print("\nPLATFORM TOTALS")

    for platform, count in totals.items():
        print(f"{platform:12} {count:>15,}")

    print("\nYEARLY AVAILABILITY")
    print(
        yearly.pivot(
            index="year",
            columns="platform",
            values="observation_count",
        ).fillna(0).astype("int64").to_string()
    )

    print("\nMONTHLY REPORT:")
    print(monthly_path)

    print("\nYEARLY REPORT:")
    print(yearly_path)

    print("\nAVAILABILITY AUDIT COMPLETE")


if __name__ == "__main__":
    main()
