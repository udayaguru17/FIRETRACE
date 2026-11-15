
from pathlib import Path
from collections import Counter
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MODIS_DIR = ROOT / "datasets" / "raw" / "modis"

files = sorted(MODIS_DIR.rglob("*.csv"))

rows = []

print(f"Inspecting {len(files):,} MODIS files...")

for index, file in enumerate(files, start=1):
    try:
        counts = Counter()

        for chunk in pd.read_csv(
            file,
            usecols=["version", "satellite"],
            dtype=str,
            chunksize=200_000
        ):
            for (satellite, version), count in (
                chunk.groupby(["satellite", "version"], dropna=False)
                .size()
                .items()
            ):
                counts[(satellite, version)] += int(count)

        for (satellite, version), count in counts.items():
            rows.append({
                "file": str(file.relative_to(ROOT)),
                "satellite": satellite,
                "version": version,
                "observations": count
            })

    except Exception as error:
        print(f"ERROR: {file}: {error}")

    if index % 500 == 0:
        print(f"Processed {index:,}/{len(files):,}")

result = pd.DataFrame(rows)

output = ROOT / "datasets" / "processed" / "diagnostics"
output.mkdir(parents=True, exist_ok=True)

report = output / "modis_version_by_file.csv"
result.to_csv(report, index=False)

print("\n--- FILE COUNTS BY VERSION ---")
print(
    result.groupby(["satellite", "version"])["file"]
    .nunique()
    .to_string()
)

print("\n--- FILES CONTAINING MULTIPLE VERSIONS ---")
mixed = (
    result.groupby("file")["version"]
    .nunique()
)
print("Mixed-version files:", int((mixed > 1).sum()))

print("\nReport saved:", report)
print("Investigation completed.")
