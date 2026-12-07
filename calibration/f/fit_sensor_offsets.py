import numpy as np

from terrasim2.k.site_observations import SiteObservations


def fit_sensor_offsets(observations: SiteObservations, modelled: np.ndarray, fit: np.ndarray | None = None, min_pairs: int = 30) -> tuple[np.ndarray, list[dict]]:
    """Fit one constant per sensor that moves the run onto that sensor's level.

    A sensor is one station at one depth interval. A probe's reading
    carries its own calibration and the soil around it, and the model's
    soil comes from a 90 m map, so the two can differ by a constant that
    says nothing about how the water moves. The offset is the mean of
    observed minus modelled over the sensor's pairs::

        adjusted = modelled + offset

    Adjusted scores then measure dynamics; the offsets themselves are the
    level error, and are returned to be reported, not hidden. To test a
    choice on held-out data, fit on the other observations (``fit``) and
    apply to all: every observation gets its sensor's offset whether or
    not it was fitted on.

    Parameters
    ----------
    observations : SiteObservations
        N points.
    modelled : ndarray (N,), m3 m-3
        The run at each observation.
    fit : ndarray of int, optional
        Indices of the observations the offsets are fitted on; all by default.
    min_pairs : int, dimensionless
        Fewest finite pairs a sensor needs among ``fit`` to get an
        offset. A sensor with fewer is left unadjusted (offset 0).

    Returns
    -------
    offsets : ndarray (N,), m3 m-3
        Each observation's sensor's offset; 0 where none was fitted.
    sensors : list of dict
        One per sensor, by station then depth: ``station`` (its name),
        ``depth_top``, ``depth_bottom`` (m), ``n`` (pairs fitted on) and
        ``offset`` (m3 m-3, None when not fitted).
    """
    modelled = np.asarray(modelled, dtype=np.float64)
    if modelled.shape != (observations.n_points,):
        raise ValueError(f"modelled must have shape ({observations.n_points},), got {modelled.shape}")
    keys = np.stack([observations.station.astype(np.float64), observations.depth_top, observations.depth_bottom], axis=1)
    unique, sensor = np.unique(keys, axis=0, return_inverse=True)
    sensor = sensor.ravel()
    used = np.zeros(observations.n_points, dtype=bool)
    used[np.arange(observations.n_points) if fit is None else np.asarray(fit, dtype=np.int64)] = True
    difference = observations.vwc - modelled
    used &= np.isfinite(difference)
    counts = np.bincount(sensor[used], minlength=len(unique))
    sums = np.bincount(sensor[used], weights=difference[used], minlength=len(unique))
    fitted = counts >= min_pairs
    offset = np.where(fitted, sums / np.maximum(counts, 1), 0.0)
    table = [
        {
            "station": observations.stations[int(station)],
            "depth_top": float(top),
            "depth_bottom": float(bottom),
            "n": int(counts[i]),
            "offset": float(offset[i]) if fitted[i] else None,
        }
        for i, (station, top, bottom) in enumerate(unique)
    ]
    return offset[sensor], table


def _example() -> tuple[SiteObservations, np.ndarray]:
    """Two stations; station a has probes at two depths. Four days each."""
    days = np.tile(np.arange("2024-01-01", "2024-01-05", dtype="datetime64[D]"), 3)
    station = [0] * 8 + [1] * 4
    top = [0.0] * 4 + [0.3] * 4 + [0.0] * 4
    bottom = [0.3] * 4 + [0.6] * 4 + [0.3] * 4
    truth = np.array([0.10, 0.20, 0.30, 0.20, 0.30, 0.32, 0.34, 0.32, 0.15, 0.25, 0.35, 0.25])
    obs = SiteObservations((1, 2), days, [0] * 12, station, station, ["a", "b"], top, bottom, truth)
    modelled = truth + np.repeat([0.05, -0.02, 0.0], 4)
    return obs, modelled


def t():
    """Each sensor's constant error is found and removed; fitting on part of the record applies to all of it;
    a sensor with too few pairs is left alone; NaN pairs do not count."""
    obs, modelled = _example()
    offsets, sensors = fit_sensor_offsets(obs, modelled, min_pairs=3)
    assert np.allclose(offsets, np.repeat([-0.05, 0.02, 0.0], 4)) and np.allclose(modelled + offsets, obs.vwc)
    assert [(s["station"], s["depth_top"], s["n"]) for s in sensors] == [("a", 0.0, 4), ("a", 0.3, 4), ("b", 0.0, 4)]
    assert np.allclose([s["offset"] for s in sensors], [-0.05, 0.02, 0.0])
    drifting = modelled + np.tile([0.0, 0.0, 0.04, 0.04], 3)
    first_half = np.flatnonzero(obs.dates <= np.datetime64("2024-01-02"))
    offsets, sensors = fit_sensor_offsets(obs, drifting, fit=first_half, min_pairs=2)
    assert np.allclose(offsets, np.repeat([-0.05, 0.02, 0.0], 4)), "fitted on the first two days only"
    assert np.allclose((drifting + offsets - obs.vwc)[[2, 3]], 0.04), "what the later days do is not absorbed"
    assert all(s["n"] == 2 for s in sensors)
    offsets, sensors = fit_sensor_offsets(obs, modelled, fit=first_half, min_pairs=3)
    assert np.all(offsets == 0) and all(s["offset"] is None for s in sensors), "two pairs are too few"
    holed = modelled.copy()
    holed[0] = np.nan
    offsets, sensors = fit_sensor_offsets(obs, holed, min_pairs=3)
    assert sensors[0]["n"] == 3 and np.isclose(sensors[0]["offset"], -0.05) and np.allclose(offsets[:4], -0.05)
    try:
        fit_sensor_offsets(obs, modelled[:5])
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a short modelled array")
