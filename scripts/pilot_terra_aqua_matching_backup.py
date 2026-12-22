
from __future__ import annotations

import csv
import math
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy.spatial import cKDTree

from terra_aqua_timestamp_utils import (
    absolute_time_difference_ns,
    nanoseconds_to_minutes,
    timestamps_to_nanoseconds,
)


ROOT = Path(__file__).resolve().parents[1]

PARQUET_PATH = (
    ROOT / "datasets" / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

OUTPUT_DIR = (
    ROOT / "datasets" / "processed" / "diagnostics"
    / "terra_aqua_matching_jan2019"
)

EARTH_RADIUS_KM = 6371.0088
MAX_DISTANCE_KM = 10.0
MAX_TIME_MINUTES = 360

DISTANCE_THRESHOLDS_KM = [1, 2, 5, 10]
TIME_THRESHOLDS_MINUTES = [30, 60, 180, 360]

COLUMNS = [
    "latitude",
    "longitude",
    "acquisition_date",
    "acquisition_datetime_utc",
    "platform",
    "type_original",
    "confidence_original",
    "confidence_scale",
    "frp_original",
    "frp_valid",
    "daynight",
    "scan",
    "track",
    "source_file",
]


def unit_sphere_coordinates(latitude, longitude):
    lat = np.radians(latitude)
    lon = np.radians(longitude)

    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.sin(lat)

    return np.column_stack((x, y, z))


def haversine_distance_km(lat1, lon1, lat2, lon2):
    lat1 = np.radians(lat1)
    lon1 = np.radians(lon1)
    lat2 = np.radians(lat2)
    lon2 = np.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        np.sin(dlat / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    )

    a = np.clip(a, 0.0, 1.0)

    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def main():
    started = time.time()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not PARQUET_PATH.exists():
        raise FileNotFoundError(PARQUET_PATH)

    print("=" * 65)
    print("FIRETRACE TERRA-AQUA MATCHING PILOT")
    print("=" * 65)
    print("Period: January 2019")
    print("Platforms: Terra and Aqua")
    print("Fire type: 0 (presumed vegetation fire)")
    print(f"Exploratory spatial envelope: {MAX_DISTANCE_KM} km")
    print(f"Exploratory time envelope: {MAX_TIME_MINUTES} minutes")

    dataset = ds.dataset(str(PARQUET_PATH), format="parquet")

    date_filter = (
        (ds.field("acquisition_date") >= date(2018, 12, 31))
        & (ds.field("acquisition_date") < date(2019, 2, 2))
    )

    platform_filter = ds.field("platform").isin(["Terra", "Aqua"])

    table = dataset.to_table(
        columns=COLUMNS,
        filter=date_filter & platform_filter,
    )

    print(f"\nLoaded records including date buffer: {table.num_rows:,}")

    df = table.to_pandas()

    df["type_original"] = (
        df["type_original"].astype(str).str.strip()
    )

    df = df[df["type_original"].isin(["0", "0.0"])].copy()

    df.reset_index(drop=True, inplace=True)
    df["pilot_row_id"] = np.arange(len(df), dtype=np.int64)

    df["acquisition_datetime_utc"] = pd.to_datetime(
        df["acquisition_datetime_utc"],
        utc=True,
    )

    df["timestamp_ns"] = timestamps_to_nanoseconds(
        df["acquisition_datetime_utc"]
    )

    df["is_target_month"] = (
        df["acquisition_date"].astype(str).str.startswith("2019-01")
    )

    terra = (
        df[df["platform"] == "Terra"]
        .copy()
        .reset_index(drop=True)
    )

    aqua = (
        df[df["platform"] == "Aqua"]
        .copy()
        .reset_index(drop=True)
    )

    print(f"Type-0 Terra observations: {len(terra):,}")
    print(f"Type-0 Aqua observations: {len(aqua):,}")

    if terra.empty or aqua.empty:
        raise RuntimeError("One or both platforms have no eligible observations.")

    terra_xyz = unit_sphere_coordinates(
        terra["latitude"].to_numpy(dtype=float),
        terra["longitude"].to_numpy(dtype=float),
    )

    aqua_xyz = unit_sphere_coordinates(
        aqua["latitude"].to_numpy(dtype=float),
        aqua["longitude"].to_numpy(dtype=float),
    )

    angular_radius = MAX_DISTANCE_KM / EARTH_RADIUS_KM
    chord_radius = 2 * math.sin(angular_radius / 2)

    tree = cKDTree(aqua_xyz)

    terra_times = terra["timestamp_ns"].to_numpy(dtype=np.int64)
    aqua_times = aqua["timestamp_ns"].to_numpy(dtype=np.int64)

    terra_jan = terra["is_target_month"].to_numpy(dtype=bool)
    aqua_jan = aqua["is_target_month"].to_numpy(dtype=bool)

    terra_lat = terra["latitude"].to_numpy(dtype=float)
    terra_lon = terra["longitude"].to_numpy(dtype=float)
    aqua_lat = aqua["latitude"].to_numpy(dtype=float)
    aqua_lon = aqua["longitude"].to_numpy(dtype=float)

    time_limits_ns = {
        minutes: minutes * 60 * 1_000_000_000
        for minutes in TIME_THRESHOLDS_MINUTES
    }

    sensitivity_counts = {
        (distance, minutes): 0
        for distance in DISTANCE_THRESHOLDS_KM
        for minutes in TIME_THRESHOLDS_MINUTES
    }

    candidate_path = OUTPUT_DIR / "candidate_pairs_jan2019.csv"

    candidate_fields = [
        "terra_pilot_row_id",
        "aqua_pilot_row_id",
        "terra_date_utc",
        "aqua_date_utc",
        "terra_datetime_utc",
        "aqua_datetime_utc",
        "terra_latitude",
        "terra_longitude",
        "aqua_latitude",
        "aqua_longitude",
        "distance_km",
        "time_difference_minutes",
        "terra_frp_mw",
        "aqua_frp_mw",
        "terra_frp_valid",
        "aqua_frp_valid",
        "terra_confidence",
        "aqua_confidence",
        "terra_confidence_scale",
        "aqua_confidence_scale",
        "terra_daynight",
        "aqua_daynight",
        "terra_scan",
        "terra_track",
        "aqua_scan",
        "aqua_track",
        "terra_source_file",
        "aqua_source_file",
    ]

    max_time_ns = time_limits_ns[MAX_TIME_MINUTES]
    candidate_pairs = 0

    with candidate_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file, fieldnames=candidate_fields
        )
        writer.writeheader()

        nearby_lists = tree.query_ball_point(
            terra_xyz, r=chord_radius
        )

        for i, nearby_indices in enumerate(nearby_lists):

            if not nearby_indices:
                continue

            nearby_indices = np.asarray(
                nearby_indices, dtype=np.int64
            )

            month_mask = (
                terra_jan[i] | aqua_jan[nearby_indices]
            )

            nearby_indices = nearby_indices[month_mask]

            if len(nearby_indices) == 0:
                continue

            time_differences_ns = absolute_time_difference_ns(
                aqua_times[nearby_indices],
                terra_times[i],
            )

            time_mask = time_differences_ns <= max_time_ns

            nearby_indices = nearby_indices[time_mask]
            time_differences_ns = time_differences_ns[time_mask]

            if len(nearby_indices) == 0:
                continue

            distances = haversine_distance_km(
                terra_lat[i],
                terra_lon[i],
                aqua_lat[nearby_indices],
                aqua_lon[nearby_indices],
            )

            time_differences_minutes = nanoseconds_to_minutes(
                time_differences_ns
            )

            for j, distance, time_difference in zip(
                nearby_indices,
                distances,
                time_differences_minutes,
            ):

                if distance > MAX_DISTANCE_KM:
                    continue

                candidate_pairs += 1

                for distance_limit in DISTANCE_THRESHOLDS_KM:

                    if distance > distance_limit:
                        continue

                    for time_limit in TIME_THRESHOLDS_MINUTES:

                        if time_difference <= time_limit:
                            sensitivity_counts[
                                (distance_limit, time_limit)
                            ] += 1

                t = terra.iloc[i]
                a = aqua.iloc[j]

                writer.writerow({
                    "terra_pilot_row_id": int(t["pilot_row_id"]),
                    "aqua_pilot_row_id": int(a["pilot_row_id"]),
                    "terra_date_utc": str(t["acquisition_date"]),
                    "aqua_date_utc": str(a["acquisition_date"]),
                    "terra_datetime_utc": t["acquisition_datetime_utc"].isoformat(),
                    "aqua_datetime_utc": a["acquisition_datetime_utc"].isoformat(),
                    "terra_latitude": t["latitude"],
                    "terra_longitude": t["longitude"],
                    "aqua_latitude": a["latitude"],
                    "aqua_longitude": a["longitude"],
                    "distance_km": round(float(distance), 5),
                    "time_difference_minutes": round(float(time_difference), 3),
                    "terra_frp_mw": t["frp_original"],
                    "aqua_frp_mw": a["frp_original"],
                    "terra_frp_valid": t["frp_valid"],
                    "aqua_frp_valid": a["frp_valid"],
                    "terra_confidence": t["confidence_original"],
                    "aqua_confidence": a["confidence_original"],
                    "terra_confidence_scale": t["confidence_scale"],
                    "aqua_confidence_scale": a["confidence_scale"],
                    "terra_daynight": t["daynight"],
                    "aqua_daynight": a["daynight"],
                    "terra_scan": t["scan"],
                    "terra_track": t["track"],
                    "aqua_scan": a["scan"],
                    "aqua_track": a["track"],
                    "terra_source_file": t["source_file"],
                    "aqua_source_file": a["source_file"],
                })

            if (i + 1) % 20000 == 0:
                elapsed = (time.time() - started) / 60
                print(
                    f"Processed Terra: {i + 1:,}/{len(terra):,} "
                    f"| Candidate pairs: {candidate_pairs:,} "
                    f"| Elapsed: {elapsed:.1f} min"
                )

    sensitivity_path = (
        OUTPUT_DIR / "matching_sensitivity_counts.csv"
    )

    with sensitivity_path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "distance_limit_km",
                "time_limit_minutes",
                "candidate_pairs",
            ],
        )

        writer.writeheader()

        for distance in DISTANCE_THRESHOLDS_KM:
            for minutes in TIME_THRESHOLDS_MINUTES:
                writer.writerow({
                    "distance_limit_km": distance,
                    "time_limit_minutes": minutes,
                    "candidate_pairs": sensitivity_counts[
                        (distance, minutes)
                    ],
                })

    elapsed = (time.time() - started) / 60

    print("\n" + "=" * 65)
    print("PILOT COMPLETED")
    print("=" * 65)
    print(f"Terra type-0 observations: {len(terra):,}")
    print(f"Aqua type-0 observations: {len(aqua):,}")
    print(f"Candidate pairs: {candidate_pairs:,}")
    print(f"Elapsed: {elapsed:.2f} minutes")

    print("\nOUTPUT FILES:")
    print(candidate_path)
    print(sensitivity_path)

    print("\nThese are candidate relationships, not confirmed fire matches.")


if __name__ == "__main__":
    main()
