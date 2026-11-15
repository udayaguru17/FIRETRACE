
from pathlib import Path
from collections import Counter

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw"
OUTPUT = ROOT / "datasets" / "processed" / "diagnostics"

CHUNK_SIZE = 250_000

DATASETS = {
    "MODIS": {
        "folder": "modis",
        "pattern": "modis_*_all_countries",
        "required": [
            "latitude", "longitude", "brightness", "scan", "track",
            "acq_date", "acq_time", "satellite", "instrument",
            "confidence", "version", "bright_t31", "frp",
            "daynight", "type",
        ],
    },
    "SUOMI_NPP": {
        "folder": "viirs_snpp",
        "pattern": "viirs-snpp_*_all_countries",
        "required": [
            "latitude", "longitude", "bright_ti4", "scan", "track",
            "acq_date", "acq_time", "satellite", "instrument",
            "confidence", "version", "bright_ti5", "frp",
            "daynight", "type",
        ],
    },
    "NOAA_20": {
        "folder": "viirs_noaa20",
        "pattern": "viirs-jpss1_*_all_countries",
        "required": [
            "latitude", "longitude", "bright_ti4", "scan", "track",
            "acq_date", "acq_time", "satellite", "instrument",
            "confidence", "version", "bright_ti5", "frp",
            "daynight", "type",
        ],
    },
}


def year_from_folder(name):
    try:
        return int(name.split("_")[-3] if name.endswith("_all_countries")
                   else name.split("_")[-2])
    except (ValueError, IndexError):
        import re
        match = re.search(r"(20\d{2})", name)
        return int(match.group(1)) if match else None


def audit_dataset(sensor, config):
    print(f"\n{'=' * 75}\nAUDITING {sensor}\n{'=' * 75}")

    sensor_root = RAW / config["folder"]
    year_folders = sorted(sensor_root.glob(config["pattern"]))

    file_results = []
    category_counts = []
    yearly = {}

    for year_folder in year_folders:
        year = year_from_folder(year_folder.name)
        csv_files = sorted(year_folder.rglob("*.csv"))

        if year is None:
            print(f"Skipping folder with unrecognized year: {year_folder.name}")
            continue

        if year not in yearly:
            yearly[year] = {
                "sensor": sensor,
                "year": year,
                "files_found": 0,
                "files_read": 0,
                "rows": 0,
                "first_date": None,
                "last_date": None,
                "invalid_dates": 0,
                "invalid_coordinates": 0,
                "out_of_range_coordinates": 0,
                "invalid_frp": 0,
                "negative_frp": 0,
                "zero_frp": 0,
                "missing_required_values": 0,
                "read_errors": 0,
            }

        summary = yearly[year]
        summary["files_found"] += len(csv_files)

        if not csv_files:
            print(f"{year}: NO CSV FILES")
            continue

        for file_path in csv_files:
            result = {
                "sensor": sensor,
                "year": year,
                "file": str(file_path.relative_to(ROOT)),
                "rows": 0,
                "status": "OK",
                "columns_missing": "",
                "first_date": None,
                "last_date": None,
                "invalid_dates": 0,
                "invalid_coordinates": 0,
                "out_of_range_coordinates": 0,
                "invalid_frp": 0,
                "negative_frp": 0,
                "zero_frp": 0,
                "missing_required_values": 0,
            }

            try:
                header = pd.read_csv(file_path, nrows=0)
                actual_columns = list(header.columns)
                missing_columns = [
                    col for col in config["required"]
                    if col not in actual_columns
                ]

                result["columns_missing"] = ";".join(missing_columns)

                if missing_columns:
                    result["status"] = "MISSING_COLUMNS"

                if not actual_columns:
                    result["status"] = "EMPTY_FILE"
                    file_results.append(result)
                    summary["read_errors"] += 1
                    continue

                for chunk in pd.read_csv(
                    file_path,
                    chunksize=CHUNK_SIZE,
                    low_memory=False,
                    on_bad_lines="error",
                ):
                    rows = len(chunk)
                    result["rows"] += rows

                    summary["rows"] += rows

                    # Required-value checks
                    available_required = [
                        col for col in config["required"]
                        if col in chunk.columns
                    ]

                    if available_required:
                        missing_count = int(
                            chunk[available_required].isna().sum().sum()
                        )
                        result["missing_required_values"] += missing_count

                    # Acquisition dates
                    if "acq_date" in chunk:
                        dates = pd.to_datetime(
                            chunk["acq_date"], errors="coerce"
                        )
                        valid_dates = dates.dropna()

                        result["invalid_dates"] += int(dates.isna().sum())

                        if not valid_dates.empty:
                            chunk_min = valid_dates.min()
                            chunk_max = valid_dates.max()

                            if result["first_date"] is None or chunk_min < result["first_date"]:
                                result["first_date"] = chunk_min

                            if result["last_date"] is None or chunk_max > result["last_date"]:
                                result["last_date"] = chunk_max

                    # Coordinates
                    lat = pd.to_numeric(
                        chunk.get("latitude"), errors="coerce"
                    )
                    lon = pd.to_numeric(
                        chunk.get("longitude"), errors="coerce"
                    )

                    invalid_coords = lat.isna() | lon.isna()
                    result["invalid_coordinates"] += int(invalid_coords.sum())

                    out_of_range = (
                        lat.notna() & lon.notna()
                        & (
                            (lat < -90) | (lat > 90)
                            | (lon < -180) | (lon > 180)
                        )
                    )
                    result["out_of_range_coordinates"] += int(out_of_range.sum())

                    # FRP
                    frp = pd.to_numeric(chunk.get("frp"), errors="coerce")
                    result["invalid_frp"] += int(frp.isna().sum())
                    result["negative_frp"] += int((frp < 0).sum())
                    result["zero_frp"] += int((frp == 0).sum())

                    # Categorical distributions
                    for column in [
                        "version", "satellite", "instrument",
                        "confidence", "type", "daynight",
                    ]:
                        if column in chunk:
                            counts = chunk[column].fillna("<NULL>").astype(str).value_counts()
                            for value, count in counts.items():
                                category_counts.append({
                                    "sensor": sensor,
                                    "year": year,
                                    "column": column,
                                    "value": value,
                                    "count": int(count),
                                })

                summary["files_read"] += 1

            except Exception as exc:
                result["status"] = "READ_ERROR"
                result["error"] = str(exc)[:500]
                summary["read_errors"] += 1

            # Update year-level totals
            for key in [
                "invalid_dates", "invalid_coordinates",
                "out_of_range_coordinates", "invalid_frp",
                "negative_frp", "zero_frp",
                "missing_required_values",
            ]:
                summary[key] += result[key]

            if result["first_date"] is not None:
                current = result["first_date"]
                if summary["first_date"] is None or current < summary["first_date"]:
                    summary["first_date"] = current

            if result["last_date"] is not None:
                current = result["last_date"]
                if summary["last_date"] is None or current > summary["last_date"]:
                    summary["last_date"] = current

            file_results.append(result)

        print(
            f"{year}: {summary['files_found']} files found | "
            f"{summary['rows']:,} observations processed"
        )

    return file_results, list(yearly.values()), category_counts


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)

    all_files = []
    all_years = []
    all_categories = []

    for sensor, config in DATASETS.items():
        files, years, categories = audit_dataset(sensor, config)
        all_files.extend(files)
        all_years.extend(years)
        all_categories.extend(categories)

    files_df = pd.DataFrame(all_files)
    years_df = pd.DataFrame(all_years)
    categories_df = pd.DataFrame(all_categories)

    files_path = OUTPUT / "historical_file_audit.csv"
    years_path = OUTPUT / "historical_yearly_summary.csv"
    categories_path = OUTPUT / "historical_category_counts.csv"

    files_df.to_csv(files_path, index=False)
    years_df.to_csv(years_path, index=False)
    categories_df.to_csv(categories_path, index=False)

    print("\n" + "=" * 75)
    print("HISTORICAL ARCHIVE AUDIT COMPLETE")
    print("=" * 75)

    if not years_df.empty:
        print("\nYEARLY SUMMARY:")
        print(
            years_df[
                ["sensor", "year", "files_found", "files_read", "rows",
                 "invalid_dates", "invalid_coordinates",
                 "out_of_range_coordinates", "invalid_frp",
                 "negative_frp", "zero_frp", "read_errors"]
            ].to_string(index=False)
        )

    print("\nTOTAL OBSERVATIONS BY SENSOR:")
    if not years_df.empty:
        print(years_df.groupby("sensor")["rows"].sum().to_string())

    print("\nREPORTS SAVED:")
    print(files_path)
    print(years_path)
    print(categories_path)


if __name__ == "__main__":
    main()
