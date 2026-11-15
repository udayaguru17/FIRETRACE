
from pathlib import Path
from collections import Counter

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "MODIS GLOBAL": ROOT / "datasets" / "raw" / "modis",
    "NOAA-20 VIIRS GLOBAL": ROOT / "datasets" / "raw" / "viirs_noaa20",
}

DUPLICATE_COLUMNS = [
    "latitude",
    "longitude",
    "acq_date",
    "acq_time",
    "satellite",
]

for dataset_name, folder in DATASETS.items():
    print("\n" + "=" * 65)
    print(dataset_name)
    print("=" * 65)

    files = sorted(folder.glob("*.txt"))

    if not files:
        print(f"ERROR: No TXT files found in {folder}")
        continue

    total_rows = 0
    total_missing = 0
    total_duplicates = 0

    all_dates = set()
    versions = Counter()
    confidence = Counter()
    satellites = Counter()
    daynight = Counter()

    min_lat = float("inf")
    max_lat = float("-inf")
    min_lon = float("inf")
    max_lon = float("-inf")

    for file in files:
        df = pd.read_csv(file)

        total_rows += len(df)
        total_missing += int(df.isna().sum().sum())

        if "latitude" in df.columns:
            lat = pd.to_numeric(df["latitude"], errors="coerce")
            min_lat = min(min_lat, lat.min())
            max_lat = max(max_lat, lat.max())

        if "longitude" in df.columns:
            lon = pd.to_numeric(df["longitude"], errors="coerce")
            min_lon = min(min_lon, lon.min())
            max_lon = max(max_lon, lon.max())

        if "acq_date" in df.columns:
            dates = pd.to_datetime(df["acq_date"], errors="coerce")
            all_dates.update(dates.dropna().dt.strftime("%Y-%m-%d"))

        if "version" in df.columns:
            versions.update(
                df["version"].dropna().astype(str).value_counts().to_dict()
            )

        if "confidence" in df.columns:
            confidence.update(
                df["confidence"]
                .dropna()
                .astype(str)
                .str.strip()
                .str.lower()
                .value_counts()
                .to_dict()
            )

        if "satellite" in df.columns:
            satellites.update(
                df["satellite"].dropna().astype(str).value_counts().to_dict()
            )

        if "daynight" in df.columns:
            daynight.update(
                df["daynight"]
                .dropna()
                .astype(str)
                .str.strip()
                .str.upper()
                .value_counts()
                .to_dict()
            )

        duplicate_columns = [
            col for col in DUPLICATE_COLUMNS if col in df.columns
        ]

        if duplicate_columns:
            total_duplicates += int(
                df.duplicated(subset=duplicate_columns).sum()
            )

    print(f"Files: {len(files):,}")
    print(f"Total observations: {total_rows:,}")
    print(f"Unique acquisition dates: {len(all_dates):,}")

    if all_dates:
        print(f"First date: {min(all_dates)}")
        print(f"Last date: {max(all_dates)}")

    print(f"Missing values: {total_missing:,}")
    print(f"Within-file duplicate observations: {total_duplicates:,}")

    if min_lat != float("inf"):
        print(f"Latitude range: {min_lat:.5f} to {max_lat:.5f}")

    if min_lon != float("inf"):
        print(f"Longitude range: {min_lon:.5f} to {max_lon:.5f}")

    print(f"Versions: {dict(versions)}")
    print(f"Confidence distribution: {dict(confidence)}")
    print(f"Satellites: {dict(satellites)}")
    print(f"Day/night distribution: {dict(daynight)}")

print("\nGLOBAL DATA QUALITY REPORT COMPLETE")
