
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODIS_DIR = PROJECT_ROOT / "datasets" / "raw" / "modis"

files = sorted(MODIS_DIR.rglob("*.csv"))

print("=" * 70)
print("FIRETRACE - MODIS VERSION INVESTIGATION")
print("=" * 70)

print(f"MODIS CSV files found: {len(files):,}")

if not files:
    raise FileNotFoundError(f"No CSV files found in {MODIS_DIR}")

version_counts = {}
satellite_counts = {}
file_version_counts = {}

for index, file in enumerate(files, start=1):
    try:
        for chunk in pd.read_csv(file, chunksize=200_000):
            chunk.columns = chunk.columns.str.strip()

            if "version" not in chunk.columns:
                continue

            if "satellite" in chunk.columns:
                counts = chunk.groupby(
                    ["satellite", "version"], dropna=False
                ).size()

                for (satellite, version), count in counts.items():
                    key = (str(satellite), str(version))
                    version_counts[key] = version_counts.get(key, 0) + int(count)

            else:
                counts = chunk["version"].value_counts(dropna=False)
                for version, count in counts.items():
                    key = ("UNKNOWN", str(version))
                    version_counts[key] = version_counts.get(key, 0) + int(count)

            if "acq_date" in chunk.columns:
                years = pd.to_datetime(
                    chunk["acq_date"], errors="coerce"
                ).dt.year.value_counts()

                for year, count in years.items():
                    satellite_counts[int(year)] = (
                        satellite_counts.get(int(year), 0) + int(count)
                    )

    except Exception as error:
        print(f"ERROR: {file}: {error}")

    if index % 250 == 0:
        print(f"Processed {index:,}/{len(files):,} files")

print("\n--- VERSION DISTRIBUTION BY SATELLITE ---")

for (satellite, version), count in sorted(version_counts.items()):
    print(f"{satellite:12} | Version {version:12} | {count:>12,} rows")

print("\n--- TOTAL VERSION ROWS ---")
print(f"{sum(version_counts.values()):,}")

print("\n--- YEAR COVERAGE ---")
for year, count in sorted(satellite_counts.items()):
    print(f"{year}: {count:,} rows")

print("\n" + "=" * 70)
print("VERSION INVESTIGATION COMPLETED")
print("=" * 70)
