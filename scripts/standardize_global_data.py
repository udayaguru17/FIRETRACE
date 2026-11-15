
from pathlib import Path
import argparse
import os
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]

INPUTS = [
    {
        "directory": ROOT / "datasets" / "raw" / "modis",
        "sensor": "MODIS",
        "platform_map": {"T": "Terra", "A": "Aqua"},
        "confidence_scale": "numeric_0_100",
        "product": "MCD14DL_NRT",
    },
    {
        "directory": ROOT / "datasets" / "raw" / "viirs_noaa20",
        "sensor": "VIIRS",
        "platform_map": {"N20": "NOAA-20"},
        "confidence_scale": "categorical",
        "product": "VJ114IMGTDL_NRT",
    },
]

OUTPUT = (
    ROOT
    / "datasets"
    / "processed"
    / "fire_observations_global_2026-09-15_to_2026-11-14.parquet"
)

CHUNK_SIZE = 200_000

SCHEMA = pa.schema([
    pa.field("latitude", pa.float64()),
    pa.field("longitude", pa.float64()),
    pa.field("acquisition_date", pa.date32()),
    pa.field("acquisition_time_utc", pa.string()),
    pa.field(
        "acquisition_datetime_utc",
        pa.timestamp("us", tz="UTC"),
    ),
    pa.field("sensor", pa.string()),
    pa.field("platform", pa.string()),
    pa.field("satellite_code", pa.string()),
    pa.field("confidence_original", pa.string()),
    pa.field("confidence_scale", pa.string()),
    pa.field("frp_original", pa.float64()),
    pa.field("frp_valid", pa.bool_()),
    pa.field("daynight", pa.string()),
    pa.field("scan", pa.float64()),
    pa.field("track", pa.float64()),
    pa.field("version", pa.string()),
    pa.field("source_product", pa.string()),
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
            f"{filename}: {invalid.sum()} non-numeric values in {name}"
        )

    return converted.astype("float64")


def make_standardized_frame(frame, config, source_file):
    sensor = config["sensor"]

    common_required = [
        "latitude",
        "longitude",
        "scan",
        "track",
        "acq_date",
        "acq_time",
        "satellite",
        "confidence",
        "version",
        "frp",
        "daynight",
    ]

    if sensor == "MODIS":
        sensor_required = ["brightness", "bright_t31"]
    else:
        sensor_required = ["bright_ti4", "bright_ti5"]

    require_columns(
        frame,
        common_required + sensor_required,
        source_file,
    )

    latitude = numeric_column(frame, "latitude", source_file)
    longitude = numeric_column(frame, "longitude", source_file)
    frp = numeric_column(frame, "frp", source_file)

    if not latitude.between(-90, 90).all():
        raise ValueError(f"{source_file}: invalid latitude detected")

    if not longitude.between(-180, 180).all():
        raise ValueError(f"{source_file}: invalid longitude detected")

    acquisition_date = pd.to_datetime(
        frame["acq_date"],
        format="%Y-%m-%d",
        errors="coerce",
    )

    acquisition_time = (
        frame["acq_time"].astype("string").str.strip()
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

    invalid_datetime = (
        acquisition_date.isna()
        | acquisition_datetime.isna()
    )

    if invalid_datetime.any():
        raise ValueError(
            f"{source_file}: "
            f"{invalid_datetime.sum()} invalid acquisition dates/times"
        )

    satellite_code = (
        frame["satellite"].astype("string").str.strip().str.upper()
    )

    platform = satellite_code.map(config["platform_map"])

    if platform.isna().any():
        unknown = satellite_code[platform.isna()].unique().tolist()

        raise ValueError(
            f"{source_file}: unexpected satellite codes: {unknown}"
        )

    daynight = (
        frame["daynight"].astype("string").str.strip().str.upper()
    )

    if not daynight.isin(["D", "N"]).all():
        raise ValueError(
            f"{source_file}: invalid day/night values detected"
        )

    empty_float = lambda: pd.Series(
        float("nan"),
        index=frame.index,
        dtype="float64",
    )

    if sensor == "MODIS":
        modis_brightness = numeric_column(
            frame, "brightness", source_file
        )
        modis_bright_t31 = numeric_column(
            frame, "bright_t31", source_file
        )
        viirs_bright_ti4 = empty_float()
        viirs_bright_ti5 = empty_float()
    else:
        modis_brightness = empty_float()
        modis_bright_t31 = empty_float()
        viirs_bright_ti4 = numeric_column(
            frame, "bright_ti4", source_file
        )
        viirs_bright_ti5 = numeric_column(
            frame, "bright_ti5", source_file
        )

    result = pd.DataFrame({
        "latitude": latitude,
        "longitude": longitude,
        "acquisition_date": acquisition_date.dt.date,
        "acquisition_time_utc": acquisition_time,
        "acquisition_datetime_utc": acquisition_datetime,
        "sensor": pd.Series(
            sensor, index=frame.index, dtype="string"
        ),
        "platform": platform.astype("string"),
        "satellite_code": satellite_code,
        "confidence_original": frame["confidence"].astype("string"),
        "confidence_scale": pd.Series(
            config["confidence_scale"],
            index=frame.index,
            dtype="string",
        ),
        "frp_original": frp,
        "frp_valid": frp.notna() & (frp >= 0),
        "daynight": daynight,
        "scan": numeric_column(frame, "scan", source_file),
        "track": numeric_column(frame, "track", source_file),
        "version": frame["version"].astype("string"),
        "source_product": pd.Series(
            config["product"],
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
    parser = argparse.ArgumentParser(
        description="Standardize global MODIS and NOAA-20 VIIRS data."
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing output file after successful processing.",
    )

    args = parser.parse_args()

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    if OUTPUT.exists() and not args.overwrite:
        print(f"Output already exists: {OUTPUT}")
        print("Use --overwrite if you intentionally want to rebuild it.")
        sys.exit(1)

    for config in INPUTS:
        if not config["directory"].is_dir():
            raise FileNotFoundError(
                f"Input directory not found: {config['directory']}"
            )

        files = sorted(config["directory"].glob("*.txt"))

        if not files:
            raise FileNotFoundError(
                f"No TXT files found in {config['directory']}"
            )

        config["files"] = files

    temporary_output = OUTPUT.with_name(OUTPUT.name + ".tmp")

    if temporary_output.exists():
        try:
            temporary_output.unlink()
        except PermissionError as exc:
            raise PermissionError(
                f"Cannot remove old temporary output: {temporary_output}. "
                "Close programs using this file and try again."
            ) from exc

    writer = None

    total_rows = {"MODIS": 0, "VIIRS": 0}
    invalid_frp = {"MODIS": 0, "VIIRS": 0}
    processed_files = {"MODIS": 0, "VIIRS": 0}

    print("FIRETRACE GLOBAL STANDARDIZATION")
    print("=" * 55)
    print(f"Output: {OUTPUT}")
    print(f"Chunk size: {CHUNK_SIZE:,}")

    try:
        writer = pq.ParquetWriter(
            temporary_output,
            SCHEMA,
            compression="zstd",
        )

        for config in INPUTS:
            sensor = config["sensor"]
            files = config["files"]

            print(f"\nProcessing {sensor}: {len(files)} files")

            for file_number, file_path in enumerate(files, start=1):
                relative_path = str(file_path.relative_to(ROOT))

                for chunk in pd.read_csv(
                    file_path,
                    chunksize=CHUNK_SIZE,
                ):
                    standardized = make_standardized_frame(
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

                    rows = len(standardized)

                    total_rows[sensor] += rows

                    invalid_frp[sensor] += int(
                        (~standardized["frp_valid"]).sum()
                    )

                processed_files[sensor] += 1

                if (
                    file_number == 1
                    or file_number % 10 == 0
                    or file_number == len(files)
                ):
                    print(
                        f"  {file_number}/{len(files)} files | "
                        f"{total_rows[sensor]:,} rows processed"
                    )

        # Finish writing and release the writer's file handle.
        writer.close()
        writer = None

        # Open the completed temporary file for verification.
        parquet_file = pq.ParquetFile(temporary_output)

        try:
            actual_rows = parquet_file.metadata.num_rows
        finally:
            # Important on Windows: release the file handle
            # before attempting to rename the file.
            parquet_file.close()

        expected_rows = sum(total_rows.values())

        if actual_rows != expected_rows:
            raise RuntimeError(
                f"Row count mismatch: expected {expected_rows}, "
                f"found {actual_rows}"
            )

        # Replace the final output only after successful verification.
        os.replace(temporary_output, OUTPUT)

    except Exception:
        if writer is not None:
            writer.close()
            writer = None

        if temporary_output.exists():
            try:
                temporary_output.unlink()
            except PermissionError:
                print(
                    "\nWARNING: Could not remove temporary file. "
                    "Close any program using it and remove it manually."
                )

        raise

    print("\n" + "=" * 55)
    print("STANDARDIZATION COMPLETED")
    print("=" * 55)

    for sensor in ["MODIS", "VIIRS"]:
        print(f"\n{sensor}")
        print(f"  Files processed: {processed_files[sensor]}")
        print(f"  Observations: {total_rows[sensor]:,}")
        print(f"  Invalid FRP records: {invalid_frp[sensor]:,}")

    print(f"\nTOTAL OBSERVATIONS: {sum(total_rows.values()):,}")
    print(f"OUTPUT FILE: {OUTPUT}")
    print(f"FILE SIZE: {OUTPUT.stat().st_size / (1024 ** 2):.2f} MB")


if __name__ == "__main__":
    main()
