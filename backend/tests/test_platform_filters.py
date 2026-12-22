from app.schemas.analytics import AnalyticsQuery
from app.schemas.observations import SatellitePlatform
from app.schemas.spatial import SpatialGridQuery
from app.services.historical_analytics import (
    PLATFORM_NAME_MAPPING as ANALYTICS_PLATFORM_NAMES,
    build_analytics_filter,
)
from app.services.spatial_aggregation import (
    PLATFORM_NAME_MAPPING as GRID_PLATFORM_NAMES,
    build_spatial_filter,
)


def test_analytics_accepts_and_translates_platform_filters():
    query = AnalyticsQuery(
        date_from="2019-01-01",
        date_to="2019-01-01",
        platforms=[
            SatellitePlatform.MODIS_TERRA,
            SatellitePlatform.VIIRS_NOAA_20,
        ],
    )

    assert query.platforms is not None
    assert [ANALYTICS_PLATFORM_NAMES[item] for item in query.platforms] == [
        "Terra",
        "NOAA-20",
    ]
    assert build_analytics_filter(query) is not None


def test_spatial_grid_accepts_and_translates_platform_filters():
    query = SpatialGridQuery(
        date_from="2019-01-01",
        date_to="2019-01-01",
        west=-180,
        south=-86,
        east=180,
        north=86,
        platforms=[
            SatellitePlatform.MODIS_AQUA,
            SatellitePlatform.VIIRS_SUOMI_NPP,
        ],
    )

    assert query.platforms is not None
    assert [GRID_PLATFORM_NAMES[item] for item in query.platforms] == [
        "Aqua",
        "Suomi-NPP",
    ]
    assert build_spatial_filter(query) is not None
