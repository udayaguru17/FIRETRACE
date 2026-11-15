
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "MODIS GLOBAL": ROOT / "datasets" / "raw" / "modis",
    "NOAA-20 VIIRS GLOBAL": ROOT / "datasets" / "raw" / "viirs_noaa20",
}

for name, folder in DATASETS.items():
    print("\n" + "=" * 65)
    print(name)
    print("=" * 65)

    files = sorted(folder.glob("*.txt"))

    if not files:
        print("ERROR: No dataset files found.")
        continue

    total_rows = 0
    invalid_lat = 0
    invalid_lon = 0
    invalid_frp = 0
    invalid_time = 0
    invalid_date = 0
    duplicate_count = 0

    duplicate_examples = []
    frp_values = []

    for file in files:
        df = pd.read_csv(file)
        total_rows += len(df)

        lat = pd.to_numeric(df["latitude"], errors="coerce")
        lon = pd.to_numeric(df["longitude"], errors="coerce")
        frp = pd.to_numeric(df["frp"], errors="coerce")

        invalid_lat += int((lat.isna() | ~lat.between(-90, 90)).sum())
        invalid_lon += int((lon.isna() | ~lon.between(-180, 180)).sum())
        invalid_frp += int((frp.isna() | (frp < 0)).sum())

        if "acq_time" in df.columns:
            times = pd.to_numeric(df["acq_time"], errors="coerce")
            invalid_time += int(
                (times.isna() | ~times.between(0, 2359) |
                 (times % 100 >= 60)).sum()
            )

        if "acq_date" in df.columns:
            dates = pd.to_datetime(df["acq_date"], errors="coerce")
            invalid_date += int(dates.isna().sum())

        duplicate_columns = [
            c for c in [
                "latitude", "longitude", "acq_date",
                "acq_time", "satellite"
            ] if c in df.columns
        ]

        duplicates = df[df.duplicated(
            subset=duplicate_columns, keep=False
        )]

        duplicate_count += int(
            df.duplicated(subset=duplicate_columns).sum()
        )

        if not duplicates.empty and len(duplicate_examples) < 5:
            duplicate_examples.append(
                duplicates[duplicate_columns].head(5)
            )

        frp_values.extend(frp.dropna().tolist())

    print(f"Total observations: {total_rows:,}")
    print(f"Invalid latitude: {invalid_lat:,}")
    print(f"Invalid longitude: {invalid_lon:,}")
    print(f"Invalid FRP: {invalid_frp:,}")
    print(f"Invalid acquisition time: {invalid_time:,}")
    print(f"Invalid acquisition date: {invalid_date:,}")
    print(f"Duplicate observations: {duplicate_count:,}")

    if frp_values:
        frp_series = pd.Series(frp_values)
        print(f"FRP minimum: {frp_series.min():.4f}")
        print(f"FRP maximum: {frp_series.max():.4f}")
        print(f"FRP median: {frp_series.median():.4f}")

    if duplicate_examples:
        print("\nDuplicate examples:")
        for example in duplicate_examples:
            print(example.to_string(index=False))

print("\nGLOBAL SCIENTIFIC VALIDATION COMPLETE")
