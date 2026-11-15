
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODIS_DIR = PROJECT_ROOT / "datasets" / "raw" / "modis"

files = sorted(MODIS_DIR.glob("*.txt"))

if not files:
    raise FileNotFoundError(f"No MODIS .txt files found in {MODIS_DIR}")

print("=" * 60)
print("FIRETRACE - MODIS DATASET INSPECTION")
print("=" * 60)

print(f"\nFiles found: {len(files)}")

frames = []

for file in files:
    try:
        df = pd.read_csv(file)
        df.columns = df.columns.str.strip()
        frames.append(df)
    except Exception as error:
        print(f"Could not read {file.name}: {error}")

if not frames:
    raise ValueError("No MODIS files could be read.")

data = pd.concat(frames, ignore_index=True)

print(f"Total observations: {len(data):,}")

print("\n--- COLUMNS ---")
print(data.columns.tolist())

print("\n--- DATA TYPES ---")
print(data.dtypes.to_string())

print("\n--- MISSING VALUES ---")
print(data.isnull().sum().to_string())

print("\n--- DUPLICATE ROWS ---")
print(f"Duplicates: {data.duplicated().sum():,}")

if "acq_date" in data.columns:
    dates = pd.to_datetime(data["acq_date"], errors="coerce")
    print("\n--- DATE RANGE ---")
    print(f"Start: {dates.min()}")
    print(f"End:   {dates.max()}")

if "satellite" in data.columns:
    print("\n--- SATELLITES ---")
    print(data["satellite"].value_counts(dropna=False).to_string())

if "latitude" in data.columns and "longitude" in data.columns:
    print("\n--- COORDINATE RANGE ---")
    print(f"Latitude:  {data['latitude'].min()} to {data['latitude'].max()}")
    print(f"Longitude: {data['longitude'].min()} to {data['longitude'].max()}")

if "frp" in data.columns:
    print("\n--- FIRE RADIATIVE POWER (FRP) ---")
    print(data["frp"].describe().to_string())

if "confidence" in data.columns:
    print("\n--- CONFIDENCE VALUES ---")
    print(data["confidence"].value_counts(dropna=False).sort_index().to_string())

print("\n" + "=" * 60)
print("MODIS INSPECTION COMPLETED")
print("=" * 60)
