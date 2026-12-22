from pathlib import Path
from itertools import combinations

import pandas as pd
import pyarrow.dataset as ds
import pyarrow.compute as pc


ROOT = Path(__file__).resolve().parents[1]

PARQUET = (
    ROOT / "datasets" / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

OUTPUT = ROOT / "datasets" / "processed" / "diagnostics"

PLATFORMS = [
    "Terra",
    "Aqua",
    "Suomi-NPP",
    "NOAA-20",
]

BATCH_SIZE = 200_000


def main():
    if not PARQUET.is_file():
        raise FileNotFoundError(PARQUET)

    OUTPUT.mkdir(parents=True, exist_ok=True)

    print("FIRETRACE DAILY SENSOR OVERLAP AUDIT")
    print("------------------------------------")
    print("Scanning:", PARQUET)

    dataset = ds.dataset(str(PARQUET), format="parquet")

    scanner = dataset.scanner(
        columns=["acquisition_date", "platform"],
        batch_size=BATCH_SIZE,
        use_threads=True,
    )

    counts = {}
    rows_scanned = 0

    for batch in scanner.to_batches():
        dates = pc.cast(
            batch.column("acquisition_date"),
            target_type=__import__("pyarrow").int32(),
        ).to_numpy(zero_copy_only=False)

        platforms = batch.column("platform").to_pylist()

        frame = pd.DataFrame({
            "date_number": dates,
            "platform": platforms,
        })

        grouped = frame.groupby(
            ["date_number", "platform"]
        ).size()

        for (date_number, platform), count in grouped.items():
            key = (int(date_number), str(platform))
            counts[key] = counts.get(key, 0) + int(count)

        rows_scanned += len(batch)

        if rows_scanned and rows_scanned % 20_000_000 < BATCH_SIZE:
            print(f"Scanned {rows_scanned:,} observations")

    print("\nRows scanned:", f"{rows_scanned:,}")

    # Convert counts into daily records.
    records = []

    for (date_number, platform), count in counts.items():
        date_value = (
            pd.Timestamp("1970-01-01")
            + pd.Timedelta(days=date_number)
        )

        records.append({
            "date": date_value,
            "platform": platform,
            "observation_count": count,
        })

    observed = pd.DataFrame(records)

    if observed.empty:
        raise RuntimeError("No observations found.")

    observed["date"] = pd.to_datetime(observed["date"])

    daily = observed.pivot_table(
        index="date",
        columns="platform",
        values="observation_count",
        aggfunc="sum",
        fill_value=0,
    )

    calendar = pd.date_range(
        "2006-01-01",
        "2025-12-31",
        freq="D",
    )

    daily = daily.reindex(
        index=calendar,
        columns=PLATFORMS,
        fill_value=0,
    )

    daily.index.name = "date"

    # Record presence separately from observation counts.
    presence = daily > 0

    daily_output = daily.copy()

    for platform in PLATFORMS:
        daily_output[f"{platform}_present"] = (
            presence[platform]
        )

    daily_output = daily_output.reset_index()

    daily_path = (
        OUTPUT / "sensor_daily_presence_2006_2025.csv"
    )

    daily_output.to_csv(daily_path, index=False)

    # Calculate pairwise same-day archive overlap.
    pair_records = []

    for first, second in combinations(PLATFORMS, 2):
        overlap = presence[first] & presence[second]

        pair_records.append({
            "platform_a": first,
            "platform_b": second,
            "days_with_both_platforms": int(overlap.sum()),
            "days_with_a_only": int(
                (presence[first] & ~presence[second]).sum()
            ),
            "days_with_b_only": int(
                (~presence[first] & presence[second]).sum()
            ),
            "days_with_neither": int(
                (~presence[first] & ~presence[second]).sum()
            ),
        })

    pair_df = pd.DataFrame(pair_records)

    pair_path = (
        OUTPUT / "sensor_pairwise_daily_overlap_2006_2025.csv"
    )

    pair_df.to_csv(pair_path, index=False)

    # Yearly daily presence and overlap.
    yearly_records = []

    for year, group in presence.groupby(presence.index.year):
        row = {"year": int(year)}

        for platform in PLATFORMS:
            row[f"{platform}_days"] = int(group[platform].sum())

        row["days_all_four_present"] = int(
            group.all(axis=1).sum()
        )

        row["days_at_least_two_present"] = int(
            (group.sum(axis=1) >= 2).sum()
        )

        yearly_records.append(row)

    yearly = pd.DataFrame(yearly_records)

    yearly_path = (
        OUTPUT / "sensor_yearly_daily_overlap_2006_2025.csv"
    )

    yearly.to_csv(yearly_path, index=False)

    print("\nPAIRWISE SAME-DAY OVERLAP")
    print(pair_df.to_string(index=False))

    print("\nYEARLY PLATFORM PRESENCE")
    print(yearly.to_string(index=False))

    print("\nDAYS WITH ALL FOUR PLATFORMS:")
    print(int(presence.all(axis=1).sum()))

    print("\nDAYS WITH AT LEAST TWO PLATFORMS:")
    print(int((presence.sum(axis=1) >= 2).sum()))

    print("\nOUTPUT FILES:")
    print(daily_path)
    print(pair_path)
    print(yearly_path)

    print("\nDAILY OVERLAP AUDIT COMPLETE")


if __name__ == "__main__":
    main()
