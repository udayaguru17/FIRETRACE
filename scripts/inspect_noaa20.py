
from pathlib import Path
import pandas as pd

DATA_DIR = Path("datasets/raw/viirs_noaa20")
files = sorted(DATA_DIR.glob("*.txt"))

print("=" * 60)
print("FIRETRACE — NOAA-20 VIIRS DATA INSPECTION")
print("=" * 60)

if not files:
    raise FileNotFoundError(f"No TXT files found in {DATA_DIR}")

frames = []

for file in files:
    df = pd.read_csv(file)
    df["source_file"] = file.name
    frames.append(df)

data = pd.concat(frames, ignore_index=True)

print(f"\nFiles loaded: {len(files):,}")
print(f"Total observations: {len(data):,}")

print("\nCOLUMNS:")
print(data.columns.tolist())

print("\nDATA TYPES:")
print(data.dtypes.to_string())

print("\nMISSING VALUES:")
print(data.isna().sum().to_string())

print("\nEXACT DUPLICATE ROWS (excluding source filename):")
print(data.drop(columns=["source_file"]).duplicated().sum())

print("\nDATE RANGE:")
if "acq_date" in data.columns:
    dates = pd.to_datetime(data["acq_date"], errors="coerce")
    print(f"Start: {dates.min()}")
    print(f"End:   {dates.max()}")
    print(f"Unique dates: {dates.nunique()}")

print("\nSATELLITE VALUES:")
for column in ["satellite", "version", "instrument"]:
    if column in data.columns:
        print(f"\n{column}:")
        print(data[column].value_counts(dropna=False).to_string())

print("\nCONFIDENCE DISTRIBUTION:")
if "confidence" in data.columns:
    print(data["confidence"].value_counts(dropna=False).to_string())

print("\nFRP STATISTICS (MW):")
if "frp" in data.columns:
    print(data["frp"].describe().to_string())

print("\nCOORDINATE RANGE:")
for column in ["latitude", "longitude"]:
    if column in data.columns:
        print(f"{column}: {data[column].min()} to {data[column].max()}")

print("\nOBSERVATIONS PER FILE — FIRST 10:")
print(data.groupby("source_file").size().head(10).to_string())

print("\nINSPECTION COMPLETE")
