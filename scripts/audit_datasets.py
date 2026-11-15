from pathlib import Path
import pandas as pd
from collections import Counter

folders = ["datasets/raw/modis", "datasets/raw/viirs_noaa20"]

for folder in folders:
    print("\n==========", folder, "==========")
    files = sorted(Path(folder).glob("*.txt"))
    total_rows = 0
    total_missing = 0
    dates = set()
    versions = Counter()

    for file in files:
        df = pd.read_csv(file)
        total_rows += len(df)
        total_missing += int(df.isna().sum().sum())
        dates.update(df["acq_date"].dropna().astype(str).unique())
        versions.update(df["version"].dropna().astype(str).unique())

    print("TOTAL FILES:", len(files))
    print("TOTAL ROWS:", total_rows)
    print("UNIQUE DATES:", len(dates))
    print("TOTAL MISSING VALUES:", total_missing)
    print("VERSIONS:", dict(versions))
