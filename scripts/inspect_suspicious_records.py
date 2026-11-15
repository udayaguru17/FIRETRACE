
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "MODIS": ROOT / "datasets" / "raw" / "modis",
    "NOAA-20 VIIRS": ROOT / "datasets" / "raw" / "viirs_noaa20",
}

for name, folder in DATASETS.items():
    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    all_negative_frp = []
    all_duplicates = []
    invalid_times = []
    total_rows = 0

    for file in sorted(folder.glob("*.txt")):
        df = pd.read_csv(file)
        total_rows += len(df)

        # Validate HH:MM acquisition time
        times = df["acq_time"].astype(str).str.strip()
        pattern = times.str.fullmatch(r"\d{2}:\d{2}")

        parsed = pd.to_datetime(
            times.where(pattern),
            format="%H:%M",
            errors="coerce"
        )

        bad_time = df[parsed.isna()]

        if not bad_time.empty:
            invalid_times.append(
                (file.name, bad_time["acq_time"].astype(str).tolist())
            )

        # Collect negative FRP records
        frp = pd.to_numeric(df["frp"], errors="coerce")
        negative = df[frp < 0].copy()

        if not negative.empty:
            negative.insert(0, "source_file", file.name)
            all_negative_frp.append(negative)

        # Collect exact duplicate rows
        duplicates = df[df.duplicated(keep=False)].copy()

        if not duplicates.empty:
            duplicates.insert(0, "source_file", file.name)
            all_duplicates.append(duplicates)

    print(f"Total observations: {total_rows:,}")
    print(f"Invalid acquisition-time records: {sum(len(x[1]) for x in invalid_times):,}")

    if invalid_times:
        print("\nINVALID TIMES:")
        for filename, values in invalid_times:
            print(filename, values[:10])
    else:
        print("All acquisition times have valid HH:MM formatting.")

    if all_negative_frp:
        negative_df = pd.concat(all_negative_frp, ignore_index=True)
        print(f"\nNegative FRP records: {len(negative_df)}")
        print(negative_df.to_string(index=False))
    else:
        print("\nNo negative FRP records.")

    if all_duplicates:
        duplicate_df = pd.concat(all_duplicates, ignore_index=True)
        print(f"\nExact duplicate rows: {len(duplicate_df)}")
        print(duplicate_df.to_string(index=False))
    else:
        print("\nNo exact duplicate rows.")

print("\nTARGETED INSPECTION COMPLETE")
