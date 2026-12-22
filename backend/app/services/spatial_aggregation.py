
from pathlib import Path

import numpy as np
import pyarrow.dataset as ds
from fastapi import HTTPException
from pyproj import Transformer

from app.schemas.spatial import (
    SpatialGridCell,
    SpatialGridQuery,
    SpatialGridResponse,
)
from app.schemas.observations import SatellitePlatform


PROJECT_ROOT = Path(__file__).resolve().parents[3]

PARQUET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "processed"
    / "fire_observations_historical_2006_2025.parquet"
)

MAX_RESPONSE_CELLS = 20_000
BATCH_SIZE = 100_000

TO_GRID = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:6933",
    always_xy=True,
)

FROM_GRID = Transformer.from_crs(
    "EPSG:6933",
    "EPSG:4326",
    always_xy=True,
)

PLATFORM_MAPPING = {
    "Terra": "modis_terra_count",
    "Aqua": "modis_aqua_count",
    "Suomi-NPP": "suomi_npp_count",
    "NOAA-20": "noaa_20_count",
}

PLATFORM_NAME_MAPPING = {
    SatellitePlatform.MODIS_TERRA: "Terra",
    SatellitePlatform.MODIS_AQUA: "Aqua",
    SatellitePlatform.VIIRS_SUOMI_NPP: "Suomi-NPP",
    SatellitePlatform.VIIRS_NOAA_20: "NOAA-20",
}


def build_spatial_filter(query: SpatialGridQuery):
    expressions = [
        (ds.field("acquisition_date") >= query.date_from)
        & (ds.field("acquisition_date") <= query.date_to)
        & (ds.field("longitude") >= query.west)
        & (ds.field("longitude") <= query.east)
        & (ds.field("latitude") >= query.south)
        & (ds.field("latitude") <= query.north)
    ]
    if query.platforms:
        expressions.append(
            ds.field("platform").isin([
                PLATFORM_NAME_MAPPING[platform]
                for platform in query.platforms
            ])
        )
    combined = expressions[0]
    for expression in expressions[1:]:
        combined = combined & expression
    return combined


def get_spatial_grid(
    query: SpatialGridQuery,
) -> SpatialGridResponse:
    """Aggregate real satellite observations into projected grid cells."""

    if not PARQUET_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Historical Parquet dataset is unavailable.",
        )

    cell_size = query.cell_size_m
    cell_data = {}
    total_observations = 0

    try:
        dataset = ds.dataset(
            str(PARQUET_PATH),
            format="parquet",
        )

        scanner = dataset.scanner(
            columns=[
                "latitude",
                "longitude",
                "platform",
                "frp_original",
                "frp_valid",
            ],
            filter=build_spatial_filter(query),
            batch_size=BATCH_SIZE,
            use_threads=True,
        )

        for batch in scanner.to_batches():
            latitudes = np.asarray(
                batch.column("latitude").to_numpy(),
                dtype=np.float64,
            )

            longitudes = np.asarray(
                batch.column("longitude").to_numpy(),
                dtype=np.float64,
            )

            platforms = np.asarray(
                batch.column("platform").to_pylist(),
                dtype=object,
            )

            frp_values = np.asarray(
                [
                    np.nan if value is None else float(value)
                    for value in batch.column("frp_original").to_pylist()
                ],
                dtype=np.float64,
            )

            frp_valid = np.asarray(
                batch.column("frp_valid").to_pylist(),
                dtype=bool,
            )

            if np.any(np.abs(latitudes) > 86):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "This EPSG:6933 grid implementation supports "
                        "latitudes from 86°S to 86°N. Polar grid "
                        "support will be added separately."
                    ),
                )

            x_coordinates, y_coordinates = TO_GRID.transform(
                longitudes,
                latitudes,
            )

            grid_x = np.floor(
                np.asarray(x_coordinates) / cell_size
            ).astype(np.int64)

            grid_y = np.floor(
                np.asarray(y_coordinates) / cell_size
            ).astype(np.int64)

            unique_cells, inverse = np.unique(
                np.column_stack((grid_x, grid_y)),
                axis=0,
                return_inverse=True,
            )

            batch_cell_counts = np.bincount(inverse)

            valid_frp_mask = frp_valid & np.isfinite(frp_values)

            batch_valid_frp_counts = np.bincount(
                inverse,
                weights=valid_frp_mask.astype(np.int64),
            ).astype(np.int64)

            batch_frp_sums = np.bincount(
                inverse,
                weights=np.where(
                    valid_frp_mask,
                    frp_values,
                    0.0,
                ),
            )

            platform_counts = {}

            for platform_name, output_key in PLATFORM_MAPPING.items():
                platform_counts[output_key] = np.bincount(
                    inverse,
                    weights=(platforms == platform_name).astype(np.int64),
                ).astype(np.int64)

            total_observations += len(latitudes)

            for index, (gx, gy) in enumerate(unique_cells):
                key = (int(gx), int(gy))

                if key not in cell_data:
                    cell_data[key] = {
                        "observation_count": 0,
                        "modis_terra_count": 0,
                        "modis_aqua_count": 0,
                        "suomi_npp_count": 0,
                        "noaa_20_count": 0,
                        "valid_frp_count": 0,
                        "total_frp_mw": 0.0,
                    }

                cell = cell_data[key]

                cell["observation_count"] += int(
                    batch_cell_counts[index]
                )

                for output_key, counts in platform_counts.items():
                    cell[output_key] += int(counts[index])

                cell["valid_frp_count"] += int(
                    batch_valid_frp_counts[index]
                )

                cell["total_frp_mw"] += float(
                    batch_frp_sums[index]
                )

                if len(cell_data) > MAX_RESPONSE_CELLS:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            "Too many grid cells for one response. "
                            "Zoom in or increase cell_size_m."
                        ),
                    )

        response_cells = []

        for (gx, gy), values in cell_data.items():
            center_x = (gx + 0.5) * cell_size
            center_y = (gy + 0.5) * cell_size

            center_lon, center_lat = FROM_GRID.transform(
                center_x,
                center_y,
            )

            # Convert all four grid corners into geographic coordinates.
            x_min = gx * cell_size
            y_min = gy * cell_size
            x_max = x_min + cell_size
            y_max = y_min + cell_size

            corner_x = [
                x_min,
                x_max,
                x_max,
                x_min,
                x_min,
            ]

            corner_y = [
                y_min,
                y_min,
                y_max,
                y_max,
                y_min,
            ]

            corner_lons, corner_lats = FROM_GRID.transform(
                corner_x,
                corner_y,
            )

            polygon_coordinates = [
                [float(lon), float(lat)]
                for lon, lat in zip(corner_lons, corner_lats)
            ]

            valid_count = values["valid_frp_count"]
            frp_total = values["total_frp_mw"]

            response_cells.append(
                SpatialGridCell(
                    grid_x=gx,
                    grid_y=gy,
                    center_longitude=center_lon,
                    center_latitude=center_lat,
                    polygon_coordinates=polygon_coordinates,
                    observation_count=values["observation_count"],
                    modis_terra_count=values["modis_terra_count"],
                    modis_aqua_count=values["modis_aqua_count"],
                    suomi_npp_count=values["suomi_npp_count"],
                    noaa_20_count=values["noaa_20_count"],
                    valid_frp_count=valid_count,
                    mean_frp_mw=(
                        frp_total / valid_count
                        if valid_count > 0
                        else None
                    ),
                    total_frp_mw=(
                        frp_total
                        if valid_count > 0
                        else None
                    ),
                )
            )

        return SpatialGridResponse(
            date_from=query.date_from,
            date_to=query.date_to,
            cell_size_m=cell_size,
            total_observations=total_observations,
            total_cells=len(response_cells),
            cells=response_cells,
        )

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Spatial aggregation failed: {exc}",
        ) from exc
