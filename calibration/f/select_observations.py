import numpy as np

from calibration.k.scoring_target import ScoringTarget
from terrasim2.k.site_observations import SiteObservations


def select_observations(observations: SiteObservations, target: ScoringTarget) -> SiteObservations:
    """The observations a target scores, out of everything a site measured.

    Without averaging, the observations over exactly the target's layers.
    With averaging, one observation per station and day: the mean content
    of that station's readings over all the target's layers, spanning
    from the shallowest top to the deepest bottom, kept only where every
    layer was read that day.

    Parameters
    ----------
    observations : SiteObservations
    target : ScoringTarget

    Returns
    -------
    SiteObservations
        On the same grid with the same station names, ordered by station
        then date when averaged. ``meta`` gains the target under
        ``"target"``.

    Raises
    ------
    ValueError
        When nothing is left to score.
    """
    in_layer = [observations.select_layer(top, bottom) for top, bottom in target.layers]
    meta = {**observations.meta, "target": target.to_dict()}
    if not target.average_layers:
        keep = np.sort(np.concatenate(in_layer))
        if keep.size == 0:
            raise ValueError(f"{target.stub} has no observations over {target.layers}")
        return _take(observations, keep, meta)
    days = observations.dates.astype(np.int64)
    key = observations.station * (days.max() + 1) + days
    keys = [key[index] for index in in_layer]
    if any(np.unique(k).size != k.size for k in keys):
        raise ValueError("a station has more than one observation of a layer on one day")
    complete = keys[0]
    for k in keys[1:]:
        complete = np.intersect1d(complete, k)
    if complete.size == 0:
        raise ValueError(f"{target.stub} has no station-day with every one of {target.layers}")
    total, count = np.zeros(complete.size), np.zeros(complete.size, dtype=np.int64)
    first = None
    for index, k in zip(in_layer, keys):
        order = np.argsort(k)
        at = order[np.searchsorted(k[order], complete)]
        total += observations.vwc[index[at]]
        count += observations.n[index[at]]
        first = index[at] if first is None else first
    return SiteObservations(
        observations.shape,
        observations.dates[first],
        observations.row[first],
        observations.col[first],
        observations.station[first],
        observations.stations,
        np.full(complete.size, min(top for top, _ in target.layers)),
        np.full(complete.size, max(bottom for _, bottom in target.layers)),
        total / len(target.layers),
        count,
        meta,
    )


def _take(observations: SiteObservations, keep: np.ndarray, meta: dict) -> SiteObservations:
    o = observations
    return SiteObservations(o.shape, o.dates[keep], o.row[keep], o.col[keep], o.station[keep], o.stations, o.depth_top[keep], o.depth_bottom[keep], o.vwc[keep], o.n[keep], meta)


def _example() -> SiteObservations:
    return SiteObservations(
        shape=(2, 2),
        dates=["2024-01-01", "2024-01-01", "2024-01-01", "2024-01-02", "2024-01-02", "2024-01-01"],
        row=[0, 0, 1, 0, 0, 1],
        col=[0, 0, 1, 0, 0, 1],
        station=[0, 0, 1, 0, 0, 1],
        stations=["a", "b"],
        depth_top=[0.05, 0.15, 0.05, 0.05, 0.25, 0.25],
        depth_bottom=[0.15, 0.25, 0.15, 0.15, 0.35, 0.35],
        vwc=[0.20, 0.30, 0.40, 0.22, 0.50, 0.44],
        n=[1, 2, 1, 1, 1, 3],
    )


def t():
    """Plain selection keeps the named layers in stored order; averaging keeps only complete station-days and
    takes the mean; nothing left is refused."""
    obs = _example()
    plain = select_observations(obs, ScoringTarget("x", 0.3, ((0.05, 0.15),)))
    assert plain.vwc.tolist() == [0.20, 0.40, 0.22] and plain.station.tolist() == [0, 1, 0] and plain.meta["target"]["stub"] == "x"
    two = select_observations(obs, ScoringTarget("x", 0.3, ((0.05, 0.15), (0.15, 0.25))))
    assert two.vwc.tolist() == [0.20, 0.30, 0.40, 0.22]
    mean = select_observations(obs, ScoringTarget("x", 0.3, ((0.05, 0.15), (0.15, 0.25)), average_layers=True))
    assert mean.n_points == 1, "only station a on the first day has both layers"
    assert np.isclose(mean.vwc[0], 0.25) and mean.n[0] == 3 and (mean.depth_top[0], mean.depth_bottom[0]) == (0.05, 0.25)
    assert str(mean.dates[0]) == "2024-01-01" and mean.station[0] == 0 and (mean.row[0], mean.col[0]) == (0, 0)
    deep = select_observations(obs, ScoringTarget("x", 0.3, ((0.05, 0.15), (0.25, 0.35)), average_layers=True))
    assert deep.n_points == 2 and np.allclose(deep.vwc, [0.36, 0.42]) and deep.station.tolist() == [0, 1], deep.vwc
    assert [str(d) for d in deep.dates] == ["2024-01-02", "2024-01-01"]
    for target in (ScoringTarget("x", 0.3, ((0.0, 0.3),)), ScoringTarget("x", 0.3, ((0.05, 0.15), (0.0, 0.3)), average_layers=True)):
        try:
            select_observations(obs, target)
        except ValueError as err:
            assert "no " in str(err)
        else:
            raise AssertionError("expected ValueError when nothing is left to score")
