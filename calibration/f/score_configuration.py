import math

import numpy as np

from terrasim2.f.score_pairs import score_pairs
from terrasim2.f.score_pairs_by_key import score_pairs_by_key
from terrasim2.k.site_observations import SiteObservations


def score_configuration(
    observations: SiteObservations,
    modelled: np.ndarray,
    min_per_date: int = 20,
    min_per_station: int = 30,
) -> dict:
    """One configuration's scores against a site's observations: level, pattern and timing.

    The whole-run scores say how close the level and the overall
    variation are. The correlation within each survey date, averaged over
    dates, says whether the wetter places are modelled wetter (the
    pattern in space); the correlation within each station, averaged over
    stations, says whether each place wets and dries at the right times.

    Parameters
    ----------
    observations : SiteObservations
    modelled : ndarray (N,), m3 m-3
        The run at each observation; NaN pairs are left out.
    min_per_date : int, dimensionless
        Fewest scored pairs a date needs to count toward ``within_date_r``.
    min_per_station : int, dimensionless
        Fewest scored pairs a station needs to count toward ``per_station_r``.

    Returns
    -------
    dict
        ``score_pairs``' entries over all pairs, plus ``within_date_r`` and
        ``per_station_r`` (dimensionless means of Pearson r, NaN when no
        group qualifies) and ``n_dates_scored`` and ``n_stations_scored``
        (the groups behind each mean).
    """
    modelled = np.asarray(modelled, dtype=np.float64)
    if modelled.shape != (observations.n_points,):
        raise ValueError(f"modelled must have shape ({observations.n_points},), got {modelled.shape}")
    scores = score_pairs(observations.vwc, modelled)
    scores["within_date_r"], scores["n_dates_scored"] = _average_group_r(observations.vwc, modelled, observations.dates, min_per_date)
    scores["per_station_r"], scores["n_stations_scored"] = _average_group_r(observations.vwc, modelled, observations.station, min_per_station)
    return scores


def _average_group_r(observed: np.ndarray, modelled: np.ndarray, keys: np.ndarray, min_pairs: int) -> tuple[float, int]:
    """Mean r over the groups with enough pairs and a defined r, and how many groups that is."""
    finite = np.isfinite(observed) & np.isfinite(modelled)
    unique, inverse, counts = np.unique(keys[finite], return_inverse=True, return_counts=True)
    enough = counts >= min_pairs
    if not enough.any():
        return float("nan"), 0
    keep = enough[inverse]
    groups = score_pairs_by_key(observed[finite][keep], modelled[finite][keep], inverse[keep])
    values = [g["r"] for g in groups.values() if not math.isnan(g["r"])]
    return (float(np.mean(values)), len(values)) if values else (float("nan"), 0)


def t():
    """Two dates with opposite spatial agreement average to zero within-date r; two stations in step and one
    against average to a third; groups under the minimum are left out, and NaN pairs do not count."""
    obs = SiteObservations(
        shape=(1, 3),
        dates=["2024-01-01"] * 3 + ["2024-01-02"] * 3,
        row=[0] * 6,
        col=[0, 1, 2, 0, 1, 2],
        station=[0, 1, 2, 0, 1, 2],
        stations=["a", "b", "c"],
        depth_top=[0.0] * 6,
        depth_bottom=[0.3] * 6,
        vwc=[0.1, 0.2, 0.3, 0.2, 0.3, 0.4],
    )
    modelled = np.array([0.1, 0.2, 0.3, 0.4, 0.3, 0.2])
    scores = score_configuration(obs, modelled, min_per_date=3, min_per_station=2)
    assert scores["n"] == 6 and scores["n_dates_scored"] == 2 and abs(scores["within_date_r"]) < 1e-12, "r of +1 and -1"
    assert scores["n_stations_scored"] == 3 and abs(scores["per_station_r"] - 1.0 / 3.0) < 1e-12, "a and b rise with the observations, c falls against them"
    few = score_configuration(obs, modelled, min_per_date=4, min_per_station=3)
    assert math.isnan(few["within_date_r"]) and few["n_dates_scored"] == 0 and math.isnan(few["per_station_r"])
    gap = modelled.copy()
    gap[0] = np.nan
    holed = score_configuration(obs, gap, min_per_date=3, min_per_station=2)
    assert holed["n"] == 5 and holed["n_dates_scored"] == 1 and abs(holed["within_date_r"] + 1.0) < 1e-12
    try:
        score_configuration(obs, modelled[:3])
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a modelled array of the wrong length")
