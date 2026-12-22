import numpy as np
from numpy.typing import ArrayLike
import pandas as pd


NANOSECONDS_PER_MINUTE = 60 * 1_000_000_000


def timestamps_to_nanoseconds(timestamps: pd.Series) -> np.ndarray:
    utc_timestamps = pd.to_datetime(
        timestamps,
        utc=True,
    )
    if utc_timestamps.isna().any():
        raise ValueError("Acquisition timestamps must not contain NaT values.")
    return utc_timestamps.dt.as_unit("ns").astype("int64").to_numpy()


def absolute_time_difference_ns(
    left_ns: ArrayLike,
    right_ns: ArrayLike,
) -> np.ndarray:
    return np.abs(
        np.asarray(left_ns, dtype=np.int64)
        - np.asarray(right_ns, dtype=np.int64)
    )


def nanoseconds_to_minutes(difference_ns: ArrayLike) -> np.ndarray:
    return np.asarray(difference_ns, dtype=np.float64) / NANOSECONDS_PER_MINUTE
