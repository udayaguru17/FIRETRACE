
from pathlib import Path
import os
import re
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw"
OUTPUT_DIR = ROOT / "datasets" / "processed"

OUTPUT = OUTPUT_DIR / "fire_observations_historical_2006_2025.parquet"
TEMP_OUTPUT = OUTPUT.with_name(OUTPUT.name + ".tmp")

CHUNK_SIZE = 200_000

INPUTS = [
    {
        "name": "MODIS",
        "directory": RAW / "modis",
        "platform_map": {
            "TERRA": "Terra",
            "AQUA": "Aqua",
        },
        "confidence_scale": "numeric_0_100",
        "required_sensor_columns": [
            "brightness",
            "bright_t31",
        ],
    },
    {
        "name": "SUOMI_NPP",
        "directory": RAW / "viirs_snpp",
        "platform_map": {
            "N": "Suomi-NPP",
        },
        "confidence_scale": "categorical",
        "required_sensor_columns": [
            "bright_ti4",
            "bright_ti5",
        ],
    },
    {
        "name": "NOAA_20",
        "directory": RAW / "viirs_noaa20",
        "platform_map": {
            "N20": "NOAA-20",
        },
        "confidence_scale": "categorical",
        "required_sensor_columns": [
            "bright_ti4",
            "bright_ti5",
        ],
    },
]

COMMON_REQUIRED = [
    "latitude",
    "longitude",
    "scan",
    "track",
    "acq_date",
    "acq_time",
    "satellite",
    "instrument",
    "confidence",
    "version",
    "frp",
    "daynight",
]

SCHEMA = pa.schema([
    pa.field("latitude", pa.float64()),
    pa.field("longitude", pa.float64()),
    pa.field("acquisition_date", pa.date32()),
    pa.field("acquisition_time_utc", pa.string()),
    pa.field("acquisition_time_original", pa.string()),
    pa.field(
        "acquisition_datetime_utc",
        pa.timestamp("us", tz="UTC"),
    ),
    pa.field("sensor", pa.string()),
    pa.field("platform", pa.string()),
    pa.field("satellite_code", pa.string()),
    pa.field("instrument", pa.string()),
    pa.field("confidence_original", pa.string()),
    pa.field("confidence_scale", pa.string()),
    pa.field("frp_original", pa.float64()),
    pa.field("frp_valid", pa.bool_()),
    pa.field("daynight", pa.string()),
    pa.field("type_original", pa.string()),
    pa.field("scan", pa.float64()),
    pa.field("track", pa.float64()),
    pa.field("version", pa.string()),
    pa.field(
        "source_product_provenance",
        pa.string(),
    ),
    pa.field("modis_brightness", pa.float64()),
    pa.field("modis_bright_t31", pa.float64()),
    pa.field("viirs_bright_ti4", pa.float64()),
    pa.field("viirs_bright_ti5", pa.float64()),
    pa.field("source_file", pa.string()),
])


def require_columns(frame, required, filename):
    missing = sorted(set(required) - set(frame.columns))

    if missing:
        raise ValueError(
            f"{filename}: missing required columns: {missing}"
        )


def numeric_column(frame, name, filename):
    original = frame[name]
    converted = pd.to_numeric(original, errors="coerce")

    invalid = original.notna() & converted.isna()

    if invalid.any():
        raise ValueError(
            f"{filename}: {invalid.sum()} non-numeric values "
            f"in column '{name}'"
        )

    return converted.astype("float64")


def empty_float(index):
    return pd.Series(
        float("nan"),
        index=index,
        dtype="float64",
    )


def standardize_chunk(frame, config, source_file):
    sensor = config["name"]

    required = (
        COMMON_REQUIRED
        + config["required_sensor_columns"]
    )

    require_columns(frame, required, source_file)

    latitude = numeric_column(frame, "latitude", source_file)
    longitude = numeric_column(frame, "longitude", source_file)
    frp = numeric_column(frame, "frp", source_file)

    if (
        latitude.isna().any()
        or not latitude.between(-90, 90).all()
    ):
        raise ValueError(f"{source_file}: invalid latitude")

    if (
        longitude.isna().any()
        or not longitude.between(-180, 180).all()
    ):
        raise ValueError(f"{source_file}: invalid longitude")

    # Preserve the original time text and normalize HHMM.
    original_time = frame["acq_time"].astype("string").str.strip()

    valid_time_format = original_time.str.fullmatch(
        r"\d{1,4}",
        na=False,
    )

    if not valid_time_format.all():
        raise ValueError(
            f"{source_file}: invalid acquisition time format"
        )

    normalized_time = original_time.str.zfill(4)

    hours = pd.to_numeric(
        normalized_time.str[:2],
        errors="coerce",
    )
    minutes = pd.to_numeric(
        normalized_time.str[2:],
        errors="coerce",
    )

    valid_clock = (
        hours.between(0, 23)
        & minutes.between(0, 59)
    )

    if not valid_clock.all():
        raise ValueError(
            f"{source_file}: acquisition time outside valid HHMM range"
        )

    acquisition_time = (
        normalized_time.str[:2]
        + ":"
        + normalized_time.str[2:]
    )

    acquisition_date = pd.to_datetime(
        frame["acq_date"].astype("string").str.strip(),
        format="%Y-%m-%d",
        errors="coerce",
    )

    datetime_text = (
        frame["acq_date"].astype("string").str.strip()
        + " "
        + acquisition_time
    )

    acquisition_datetime = pd.to_datetime(
        datetime_text,
        format="%Y-%m-%d %H:%M",
        errors="coerce",
        utc=True,
    )

    if acquisition_date.isna().any():
        raise ValueError(
            f"{source_file}: invalid acquisition date"
        )

    if acquisition_datetime.isna().any():
        raise ValueError(
            f"{source_file}: invalid acquisition datetime"
        )

    satellite_code = (
        frame["satellite"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    platform = satellite_code.map(config["platform_map"])

    if platform.isna().any():
        unknown = (
            satellite_code[platform.isna()]
            .unique()
            .tolist()
        )
        raise ValueError(
            f"{source_file}: unknown satellite codes: {unknown}"
        )

    daynight = (
        frame["daynight"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    if not daynight.isin(["D", "N"]).all():
        raise ValueError(
            f"{source_file}: invalid day/night values"
        )

    if sensor == "MODIS":
        modis_brightness = numeric_column(
            frame, "brightness", source_file
        )
        modis_bright_t31 = numeric_column(
            frame, "bright_t31", source_file
        )
        viirs_bright_ti4 = empty_float(frame.index)
        viirs_bright_ti5 = empty_float(frame.index)
    else:
        modis_brightness = empty_float(frame.index)
        modis_bright_t31 = empty_float(frame.index)
        viirs_bright_ti4 = numeric_column(
            frame, "bright_ti4", source_file
        )
        viirs_bright_ti5 = numeric_column(
            frame, "bright_ti5", source_file
        )

    # Keep version as text. Do not reinterpret collection/version labels.
    version = frame["version"].astype("string").str.strip()

    # Type is retained as supplied; it is not used to discard observations.
    if "type" in frame.columns:
        type_original = frame["type"].astype("string")
    else:
        type_original = pd.Series(
            pd.NA,
            index=frame.index,
            dtype="string",
        )

    result = pd.DataFrame({
        "latitude": latitude,
        "longitude": longitude,
        "acquisition_date": acquisition_date.dt.date,
        "acquisition_time_utc": acquisition_time,
        "acquisition_time_original": original_time,
        "acquisition_datetime_utc": acquisition_datetime,
        "sensor": pd.Series(
            sensor,
            index=frame.index,
            dtype="string",
        ),
        "platform": platform.astype("string"),
        "satellite_code": satellite_code,
        "instrument": frame["instrument"].astype("string"),
        "confidence_original": frame["confidence"].astype("string"),
        "confidence_scale": pd.Series(
            config["confidence_scale"],
            index=frame.index,
            dtype="string",
        ),
        "frp_original": frp,
        "frp_valid": frp.notna() & (frp >= 0),
        "daynight": daynight,
        "type_original": type_original,
        "scan": numeric_column(frame, "scan", source_file),
        "track": numeric_column(frame, "track", source_file),
        "version": version,
        "source_product_provenance": pd.Series(
            "HISTORICAL_FIRMS_EXPORT_UNVERIFIED",
            index=frame.index,
            dtype="string",
        ),
        "modis_brightness": modis_brightness,
        "modis_bright_t31": modis_bright_t31,
        "viirs_bright_ti4": viirs_bright_ti4,
        "viirs_bright_ti5": viirs_bright_ti5,
        "source_file": pd.Series(
            source_file,
            index=frame.index,
            dtype="string",
        ),
    })

    return result


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if OUTPUT.exists():
        print(f"Output already exists: {OUTPUT}")
        print("This script will not overwrite it automatically.")
        print("Move or rename the existing output before rebuilding.")
        sys.exit(1)

    if TEMP_OUTPUT.exists():
        TEMP_OUTPUT.unlink()

    for config in INPUTS:
        directory = config["directory"]

        if not directory.is_dir():
            raise FileNotFoundError(
                f"Input directory missing: {directory}"
            )

        config["files"] = sorted(directory.rglob("*.csv"))

        if not config["files"]:
            raise FileNotFoundError(
                f"No historical CSV files found in {directory}"
            )

    print("=" * 70)
    print("FIRETRACE HISTORICAL GLOBAL STANDARDIZATION")
    print("=" * 70)
    print("Output:", OUTPUT)
    print("Chunk size:", f"{CHUNK_SIZE:,}")
    print("Original files will not be modified.")
    print("Duplicate observations will not be removed.")
    print("FRP-invalid observations will be retained and flagged.")

    writer = None

    total_rows = {}
    invalid_frp = {}
    processed_files = {}

    try:
        writer = pq.ParquetWriter(
            TEMP_OUTPUT,
            SCHEMA,
            compression="zstd",
        )

        for config in INPUTS:
            sensor = config["name"]
            files = config["files"]

            total_rows[sensor] = 0
            invalid_frp[sensor] = 0
            processed_files[sensor] = 0

            print("\n" + "-" * 65)
            print(f"{sensor}: {len(files):,} CSV files")
            print("-" * 65)

            for file_number, file_path in enumerate(
                files,
                start=1,
            ):
                relative_path = str(file_path.relative_to(ROOT))

                dtype_map = {
                    "acq_date": "string",
                    "acq_time": "string",
                    "satellite": "string",
                    "instrument": "string",
                    "confidence": "string",
                    "version": "string",
                    "daynight": "string",
                    "type": "string",
                }

                for chunk in pd.read_csv(
                    file_path,
                    chunksize=CHUNK_SIZE,
                    dtype=dtype_map,
                ):
                    standardized = standardize_chunk(
                        chunk,
                        config,
                        relative_path,
                    )

                    table = pa.Table.from_pandas(
                        standardized,
                        schema=SCHEMA,
                        preserve_index=False,
                        safe=True,
                    )

                    writer.write_table(
                        table,
                        row_group_size=CHUNK_SIZE,
                    )

                    total_rows[sensor] += len(standardized)

                    invalid_frp[sensor] += int(
                        (~standardized["frp_valid"]).sum()
                    )

                processed_files[sensor] += 1

                if (
                    file_number == 1
                    or file_number % 25 == 0
                    or file_number == len(files)
                ):
                    print(
                        f"{file_number:,}/{len(files):,} files | "
                        f"{total_rows[sensor]:,} observations"
                    )

        writer.close()
        writer = None

        parquet_file = pq.ParquetFile(TEMP_OUTPUT)

        try:
            actual_rows = parquet_file.metadata.num_rows
        finally:
            parquet_file.close()

        expected_rows = sum(total_rows.values())

        if actual_rows != expected_rows:
            raise RuntimeError(
                f"Parquet row mismatch: expected {expected_rows:,}, "
                f"found {actual_rows:,}"
            )

        os.replace(TEMP_OUTPUT, OUTPUT)

    except Exception:
        if writer is not None:
            writer.close()
            writer = None

        if TEMP_OUTPUT.exists():
            try:
                TEMP_OUTPUT.unlink()
            except PermissionError:
                print("WARNING: Could not remove temporary output.")

        raise

    print("\n" + "=" * 70)
    print("HISTORICAL STANDARDIZATION COMPLETED")
    print("=" * 70)

    for sensor in total_rows:
        print(f"\n{sensor}")
        print(f"  Files processed: {processed_files[sensor]:,}")
        print(f"  Observations: {total_rows[sensor]:,}")
        print(f"  FRP-invalid records: {invalid_frp[sensor]:,}")

    print("\nTOTAL OBSERVATIONS:", f"{actual_rows:,}")
    print("OUTPUT:", OUTPUT)
    print(
        "OUTPUT SIZE:",
        f"{OUTPUT.stat().st_size / (1024 ** 3):.2f} GB",
    )


if __name__ == "__main__":
    main()
