import numpy as np


def compute_daily_means(times: np.ndarray, values: np.ndarray, min_readings: int = 1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sub-daily readings averaged into one value per calendar day.

    A reading stamped midnight closes the day before it: OzNet stamps
    the end of each averaging period, so 00:00 holds the last half hour
    (or twenty minutes) of the previous day.

    Parameters
    ----------
    times : ndarray (N,) of datetime64
        The end of each reading's period, in any order.
    values : ndarray (S, N)
        Readings per sensor, NaN where missing.
    min_readings : int, dimensionless
        Fewest readings a sensor needs on a day for that day's mean to
        be kept.

    Returns
    -------
    dates : ndarray (D,) of datetime64[D]
        Every day from the first to the last with a reading, without gaps.
    means : ndarray (S, D)
        Each sensor's mean over the day's readings; NaN with fewer than
        ``min_readings``.
    counts : ndarray (S, D) of int
        The readings behind each mean, before the minimum is applied.
    """
    values = np.asarray(values, dtype=np.float64)
    times = np.asarray(times, dtype="datetime64[m]")
    if values.ndim != 2 or values.shape[1] != times.size:
        raise ValueError(f"values must have shape (S, {times.size}), got {values.shape}")
    if times.size == 0:
        return np.empty(0, dtype="datetime64[D]"), np.empty((values.shape[0], 0)), np.empty((values.shape[0], 0), dtype=np.int64)
    days = (times - np.timedelta64(1, "m")).astype("datetime64[D]")
    first = days.min()
    index = (days - first).astype(np.int64)
    n_days = int(index.max()) + 1
    finite = np.isfinite(values)
    counts = np.zeros((values.shape[0], n_days), dtype=np.int64)
    totals = np.zeros((values.shape[0], n_days))
    for sensor in range(values.shape[0]):
        counts[sensor] = np.bincount(index[finite[sensor]], minlength=n_days)
        totals[sensor] = np.bincount(index[finite[sensor]], weights=values[sensor, finite[sensor]], minlength=n_days)
    with np.errstate(divide="ignore", invalid="ignore"):
        means = np.where(counts >= max(min_readings, 1), totals / counts, np.nan)
    return first + np.arange(n_days), means, counts


def t():
    """Hand-computed: midnight closes the previous day, a day without readings is kept as NaN, missing readings
    do not count, and the minimum drops thin days."""
    times = np.array(["2024-01-01T12:00", "2024-01-02T00:00", "2024-01-02T00:30", "2024-01-04T06:00", "2024-01-01T06:00"], dtype="datetime64[m]")
    values = np.array([[10.0, 20.0, 30.0, 40.0, 30.0], [1.0, np.nan, 3.0, np.nan, np.nan]])
    dates, means, counts = compute_daily_means(times, values)
    assert [str(d) for d in dates] == ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    assert np.allclose(means[0], [20.0, 30.0, np.nan, 40.0], equal_nan=True) and counts[0].tolist() == [3, 1, 0, 1]
    assert np.allclose(means[1], [1.0, 3.0, np.nan, np.nan], equal_nan=True) and counts[1].tolist() == [1, 1, 0, 0]
    _, thin, kept = compute_daily_means(times, values, min_readings=2)
    assert np.allclose(thin[0], [20.0, np.nan, np.nan, np.nan], equal_nan=True) and kept[0].tolist() == [3, 1, 0, 1]
    empty = compute_daily_means(np.empty(0, dtype="datetime64[m]"), np.empty((2, 0)))
    assert empty[0].size == 0 and empty[1].shape == (2, 0)
    try:
        compute_daily_means(times, values[:, :3])
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for values of another length")
