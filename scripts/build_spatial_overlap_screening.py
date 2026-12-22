
from pathlib import Path
import csv
import sqlite3
import time

import numpy as np
import pyarrow.parquet as pq


# ============================================================
# FIRETRACE
# Global monthly spatial-overlap screening
# Period: 2012-2025
# Grid: 1 degree x 1 degree
#
# This is preliminary spatial screening, NOT fire matching.
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

PARQUET_PATH = (
    ROOT / "datasets" / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

DIAGNOSTICS_DIR = (
    ROOT / "datasets" / "processed" / "diagnostics"
)

DATABASE_PATH = (
    DIAGNOSTICS_DIR
    / "spatial_overlap_screening_2012_2025.sqlite"
)

BATCH_SIZE = 200_000

START_DATE = np.datetime64("2012-01-01", "D")
END_DATE = np.datetime64("2026-01-01", "D")
START_MONTH = np.datetime64("2012-01", "M").astype(np.int64)

GRID_CELLS = 180 * 360

PLATFORMS = {
    0: "MODIS_TERRA",
    1: "MODIS_AQUA",
    2: "VIIRS_SUOMI_NPP",
    3: "VIIRS_NOAA_20",
}

PLATFORM_PAIRS = [
    (0, 1),
    (0, 2),
    (0, 3),
    (1, 2),
    (1, 3),
    (2, 3),
]


def identify_platform(value):
    if value is None:
        return -1

    name = str(value).strip().upper()
    name = name.replace("-", "_").replace(" ", "_")

    if "TERRA" in name:
        return 0

    if "AQUA" in name:
        return 1

    if "NOAA" in name and (
        "20" in name or "J1" in name or "JPSS1" in name
    ):
        return 3

    if "NPP" in name or "SUOMI" in name:
        return 2

    return -1


def create_database():
    DIAGNOSTICS_DIR.mkdir(parents=True, exist_ok=True)

    if DATABASE_PATH.exists():
        DATABASE_PATH.unlink()

    for suffix in ("-wal", "-shm"):
        extra = Path(str(DATABASE_PATH) + suffix)
        if extra.exists():
            extra.unlink()

    connection = sqlite3.connect(DATABASE_PATH)

    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute("PRAGMA temp_store=FILE")
    connection.execute("PRAGMA cache_size=-64000")

    connection.execute("""
        CREATE TABLE presence (
            month_index INTEGER NOT NULL,
            cell_id INTEGER NOT NULL,
            platform_id INTEGER NOT NULL,
            PRIMARY KEY (month_index, cell_id, platform_id)
        ) WITHOUT ROWID
    """)

    connection.commit()
    return connection


def scan_parquet(connection):
    if not PARQUET_PATH.exists():
        raise FileNotFoundError(
            f"Parquet dataset not found: {PARQUET_PATH}"
        )

    parquet_file = pq.ParquetFile(PARQUET_PATH)

    required_columns = [
        "acquisition_date",
        "latitude",
        "longitude",
        "platform",
    ]

    missing = [
        name for name in required_columns
        if name not in parquet_file.schema_arrow.names
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    total_scanned = 0
    period_rows = 0
    valid_rows = 0
    unrecognized_rows = 0

    started = time.time()

    print("\nStarting historical Parquet scan...")
    print(f"Input: {PARQUET_PATH}")
    print(f"Batch size: {BATCH_SIZE:,}")
    print("Period: 2012-01-01 to 2025-12-31\n")

    for batch in parquet_file.iter_batches(
        batch_size=BATCH_SIZE,
        columns=required_columns,
    ):
        total_scanned += batch.num_rows

        # IMPORTANT:
        # The batch contains only the four requested columns,
        # in exactly this order:
        # 0 = acquisition_date
        # 1 = latitude
        # 2 = longitude
        # 3 = platform

        # Convert Arrow date32 directly to NumPy dates.
        dates = batch.column(0).to_numpy(
            zero_copy_only=False
        ).astype("datetime64[D]")

        date_mask = (
            (dates >= START_DATE)
            & (dates < END_DATE)
        )

        if not np.any(date_mask):
            if total_scanned % 10_000_000 < BATCH_SIZE:
                print(f"Scanned {total_scanned:,} rows...")
            continue

        period_rows += int(np.count_nonzero(date_mask))

        positions = np.flatnonzero(date_mask)

        selected_dates = dates[date_mask]

        month_values = (
            selected_dates.astype("datetime64[M]")
            .astype(np.int64)
            - START_MONTH
        ).astype(np.int32)

        latitudes = (
            batch.column(1)
            .to_numpy(zero_copy_only=False)[date_mask]
            .astype(np.float64, copy=False)
        )

        longitudes = (
            batch.column(2)
            .to_numpy(zero_copy_only=False)[date_mask]
            .astype(np.float64, copy=False)
        )

        platform_values = batch.column(3).to_pylist()

        platform_ids = np.asarray(
            [
                identify_platform(platform_values[int(pos)])
                for pos in positions
            ],
            dtype=np.int8,
        )

        valid_coordinates = (
            np.isfinite(latitudes)
            & np.isfinite(longitudes)
            & (latitudes >= -90)
            & (latitudes <= 90)
            & (longitudes >= -180)
            & (longitudes <= 180)
        )

        recognized_platforms = (
            (platform_ids >= 0)
            & (platform_ids <= 3)
        )

        unrecognized_rows += int(
            np.count_nonzero(
                valid_coordinates & ~recognized_platforms
            )
        )

        valid = valid_coordinates & recognized_platforms

        if not np.any(valid):
            continue

        month_values = month_values[valid]
        latitudes = latitudes[valid]
        longitudes = longitudes[valid]
        platform_ids = platform_ids[valid]

        valid_rows += len(month_values)

        # Convert coordinates to 1-degree grid cells.
        latitude_bins = np.floor(
            latitudes + 90
        ).astype(np.int16)

        longitude_bins = np.floor(
            longitudes + 180
        ).astype(np.int16)

        # Keep exact +90 and +180 coordinates inside the grid.
        latitude_bins = np.clip(latitude_bins, 0, 179)
        longitude_bins = np.clip(longitude_bins, 0, 359)

        cell_ids = (
            latitude_bins.astype(np.int32) * 360
            + longitude_bins.astype(np.int32)
        )

        # Store unique month-cell combinations per platform.
        for platform_id in range(4):
            mask = platform_ids == platform_id

            if not np.any(mask):
                continue

            packed = (
                month_values[mask].astype(np.int64)
                * GRID_CELLS
                + cell_ids[mask].astype(np.int64)
            )

            unique_keys = np.unique(packed)

            unique_months = unique_keys // GRID_CELLS
            unique_cells = unique_keys % GRID_CELLS

            connection.executemany(
                """
                INSERT OR IGNORE INTO presence
                (month_index, cell_id, platform_id)
                VALUES (?, ?, ?)
                """,
                (
                    (int(month), int(cell), platform_id)
                    for month, cell in zip(
                        unique_months,
                        unique_cells,
                    )
                ),
            )

        connection.commit()

        if total_scanned % 10_000_000 < BATCH_SIZE:
            elapsed = (time.time() - started) / 60

            print(
                f"Scanned: {total_scanned:,} | "
                f"Period rows: {period_rows:,} | "
                f"Valid rows: {valid_rows:,} | "
                f"Elapsed: {elapsed:.1f} min"
            )

    unique_count = connection.execute(
        "SELECT COUNT(*) FROM presence"
    ).fetchone()[0]

    print("\nParquet scan completed.")
    print(f"Total rows scanned: {total_scanned:,}")
    print(f"Rows in requested period: {period_rows:,}")
    print(f"Valid rows processed: {valid_rows:,}")
    print(f"Unrecognized platform rows: {unrecognized_rows:,}")
    print(f"Unique monthly platform-cell combinations: {unique_count:,}")

    return {
        "total_scanned": total_scanned,
        "period_rows": period_rows,
        "valid_rows": valid_rows,
        "unrecognized_rows": unrecognized_rows,
        "unique_presence_rows": unique_count,
    }


def build_reports(connection, scan_stats):
    print("\nCalculating spatial overlap reports...")

    monthly_counts = {}

    rows = connection.execute("""
        SELECT month_index, platform_id, COUNT(*)
        FROM presence
        GROUP BY month_index, platform_id
        ORDER BY month_index, platform_id
    """).fetchall()

    for month_index, platform_id, count in rows:
        monthly_counts[(month_index, platform_id)] = count

    pair_shared = {}

    rows = connection.execute("""
        SELECT
            a.month_index,
            a.platform_id,
            b.platform_id,
            COUNT(*)
        FROM presence AS a
        JOIN presence AS b
          ON a.month_index = b.month_index
         AND a.cell_id = b.cell_id
        WHERE a.platform_id < b.platform_id
        GROUP BY
            a.month_index,
            a.platform_id,
            b.platform_id
    """).fetchall()

    for month_index, platform_a, platform_b, count in rows:
        pair_shared[
            (month_index, platform_a, platform_b)
        ] = count

    all_four = {}

    rows = connection.execute("""
        SELECT a.month_index, COUNT(*)
        FROM presence AS a
        JOIN presence AS b
          ON a.month_index = b.month_index
         AND a.cell_id = b.cell_id
        JOIN presence AS c
          ON a.month_index = c.month_index
         AND a.cell_id = c.cell_id
        JOIN presence AS d
          ON a.month_index = d.month_index
         AND a.cell_id = d.cell_id
        WHERE a.platform_id = 0
          AND b.platform_id = 1
          AND c.platform_id = 2
          AND d.platform_id = 3
        GROUP BY a.month_index
    """).fetchall()

    for month_index, count in rows:
        all_four[month_index] = count

    monthly_path = (
        DIAGNOSTICS_DIR
        / "sensor_monthly_spatial_presence_2012_2025.csv"
    )

    pairwise_monthly_path = (
        DIAGNOSTICS_DIR
        / "sensor_pairwise_monthly_spatial_overlap_2012_2025.csv"
    )

    yearly_path = (
        DIAGNOSTICS_DIR
        / "sensor_yearly_spatial_overlap_2012_2025.csv"
    )

    pairwise_yearly_path = (
        DIAGNOSTICS_DIR
        / "sensor_pairwise_yearly_spatial_overlap_2012_2025.csv"
    )

    monthly_output = []
    pairwise_monthly_output = []

    yearly_totals = {}
    pairwise_yearly_totals = {}

    for month_index in range(14 * 12):
        year = 2012 + month_index // 12
        month = month_index % 12 + 1

        for platform_id, platform_name in PLATFORMS.items():
            count = monthly_counts.get(
                (month_index, platform_id),
                0,
            )

            monthly_output.append([
                year,
                month,
                platform_name,
                count,
            ])

            key = (year, platform_id)
            yearly_totals[key] = (
                yearly_totals.get(key, 0) + count
            )

        for platform_a, platform_b in PLATFORM_PAIRS:
            shared = pair_shared.get(
                (month_index, platform_a, platform_b),
                0,
            )

            a_total = monthly_counts.get(
                (month_index, platform_a), 0
            )

            b_total = monthly_counts.get(
                (month_index, platform_b), 0
            )

            a_only = a_total - shared
            b_only = b_total - shared

            pairwise_monthly_output.append([
                year,
                month,
                PLATFORMS[platform_a],
                PLATFORMS[platform_b],
                shared,
                a_only,
                b_only,
            ])

            key = (year, platform_a, platform_b)

            totals = pairwise_yearly_totals.setdefault(
                key, [0, 0, 0]
            )

            totals[0] += shared
            totals[1] += a_only
            totals[2] += b_only

    with monthly_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            "year",
            "month",
            "platform",
            "occupied_1deg_monthly_cells",
        ])
        writer.writerows(monthly_output)

    with pairwise_monthly_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            "year",
            "month",
            "platform_a",
            "platform_b",
            "shared_monthly_cells",
            "platform_a_only_cells",
            "platform_b_only_cells",
        ])
        writer.writerows(pairwise_monthly_output)

    yearly_output = []

    for year in range(2012, 2026):
        platform_values = [
            yearly_totals.get((year, pid), 0)
            for pid in range(4)
        ]

        all_four_total = sum(
            count
            for month_index, count in all_four.items()
            if 2012 + month_index // 12 == year
        )

        yearly_output.append([
            year,
            *platform_values,
            all_four_total,
        ])

    with yearly_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            "year",
            "terra_occupied_monthly_cells",
            "aqua_occupied_monthly_cells",
            "suomi_npp_occupied_monthly_cells",
            "noaa_20_occupied_monthly_cells",
            "all_four_shared_monthly_cells",
        ])
        writer.writerows(yearly_output)

    pairwise_yearly_output = []

    for year in range(2012, 2026):
        for platform_a, platform_b in PLATFORM_PAIRS:
            shared, a_only, b_only = (
                pairwise_yearly_totals.get(
                    (year, platform_a, platform_b),
                    [0, 0, 0],
                )
            )

            pairwise_yearly_output.append([
                year,
                PLATFORMS[platform_a],
                PLATFORMS[platform_b],
                shared,
                a_only,
                b_only,
            ])

    with pairwise_yearly_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            "year",
            "platform_a",
            "platform_b",
            "shared_monthly_cells",
            "platform_a_only_cells",
            "platform_b_only_cells",
        ])
        writer.writerows(pairwise_yearly_output)

    print("\nReports created successfully:")

    for path in [
        monthly_path,
        pairwise_monthly_path,
        yearly_path,
        pairwise_yearly_path,
    ]:
        print(f"  {path}")

    print("\nScan summary:")
    for key, value in scan_stats.items():
        print(f"  {key}: {value:,}")


def main():
    print("=" * 65)
    print("FIRETRACE SPATIAL OVERLAP SCREENING")
    print("=" * 65)

    print("\nCreating disk-backed SQLite database...")
    connection = create_database()

    try:
        scan_stats = scan_parquet(connection)
        build_reports(connection, scan_stats)

        print("\nSQLite database retained at:")
        print(DATABASE_PATH)

        print("\nSPATIAL OVERLAP SCREENING COMPLETED.")

    except Exception:
        print(
            "\nScreening failed. Original Parquet data "
            "and previous reports were not modified."
        )
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    main()
