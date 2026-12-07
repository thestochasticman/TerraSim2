import numpy as np

from calibration.f.compute_objective_value import compute_objective_value
from calibration.f.fit_sensor_offsets import fit_sensor_offsets
from calibration.f.score_configuration import score_configuration
from calibration.f.split_dates_into_folds import split_dates_into_folds
from terrasim2.k.site_observations import SiteObservations


def cross_validate_grid(observations: SiteObservations, modelled: np.ndarray, n_folds: int = 4, objective: str = "kge", fit_offsets: bool = False, min_pairs: int = 30) -> dict:
    """Choose a configuration with part of the record held out, and score it on that part.

    A run does not depend on which observations it is scored against, so
    every configuration is run once and the choice is repeated on its
    stored values. Each consecutive period of the record in turn is held
    out: the configuration with the best objective on the other periods
    is chosen, and scored on the held-out one. Pooling each period's
    held-out values gives one set of scores no part of which was used to
    choose the configuration behind it. Beside it stands the usual
    in-sample result: the configuration best over the whole record,
    scored on the whole record. The gap between the two is how optimistic
    the in-sample scores are.

    The start state comes from the first survey date for every
    configuration, so the first period's observations are not fully
    independent of its runs.

    With ``fit_offsets`` every configuration is first moved onto each
    sensor's level by ``fit_sensor_offsets``, fitted only on the
    observations the choice is made on: the other periods for a held-out
    period, the whole record in sample. A held-out period is therefore
    scored with offsets it had no part in. The scores then say how well
    the dynamics are reproduced once each sensor's level is conceded.

    Parameters
    ----------
    observations : SiteObservations
        What every configuration was read at, N points.
    modelled : ndarray (C, N), m3 m-3
        Each configuration's content at each observation.
    n_folds : int, dimensionless
        Consecutive periods to hold out in turn, by ``split_dates_into_folds``.
    objective : str
        What "best" means, one of ``compute_objective_value``'s names.
    fit_offsets : bool
        Fit one offset per sensor before choosing and scoring.
    min_pairs : int, dimensionless
        Fewest pairs a sensor needs to be given an offset.

    Returns
    -------
    dict
        ``objective``, ``n_folds``; ``in_sample`` with the chosen
        ``configuration`` (index into the first axis) and its ``scores``;
        ``folds``, one entry per period with ``start`` and ``end`` (ISO
        dates), ``n``, the ``configuration`` chosen without it, and that
        configuration's ``training`` and ``held_out`` scores;
        ``held_out``, the pooled scores; ``n_distinct_chosen``, how many
        different configurations the periods chose; ``fit_offsets``. With
        offsets, ``in_sample`` also has ``unadjusted`` (the chosen
        configuration's scores without them) and ``sensors``
        (``fit_sensor_offsets``' table for it).
    """
    modelled = np.asarray(modelled, dtype=np.float64)
    if modelled.ndim != 2 or modelled.shape[1] != observations.n_points:
        raise ValueError(f"modelled must have shape (C, {observations.n_points}), got {modelled.shape}")
    fold = split_dates_into_folds(observations.dates, n_folds)
    everything = np.arange(observations.n_points)
    whole = _adjust(observations, modelled, everything, fit_offsets, min_pairs)
    best = _choose(observations, whole, everything, objective)
    pooled = np.full(observations.n_points, np.nan)
    folds = []
    for f in range(n_folds):
        held, training = np.flatnonzero(fold == f), np.flatnonzero(fold != f)
        adjusted = _adjust(observations, modelled, training, fit_offsets, min_pairs)
        chosen = _choose(observations, adjusted, training, objective)
        pooled[held] = adjusted[chosen, held]
        folds.append(
            {
                "start": str(observations.dates[held].min()),
                "end": str(observations.dates[held].max()),
                "n": int(held.size),
                "configuration": chosen,
                "training": _score(observations, adjusted[chosen], training),
                "held_out": _score(observations, adjusted[chosen], held),
            }
        )
    in_sample = {"configuration": best, "scores": score_configuration(observations, whole[best])}
    if fit_offsets:
        in_sample["unadjusted"] = score_configuration(observations, modelled[best])
        in_sample["sensors"] = fit_sensor_offsets(observations, modelled[best], everything, min_pairs)[1]
    return {
        "objective": objective,
        "n_folds": n_folds,
        "fit_offsets": fit_offsets,
        "in_sample": in_sample,
        "folds": folds,
        "held_out": score_configuration(observations, pooled),
        "n_distinct_chosen": len({entry["configuration"] for entry in folds}),
    }


def _adjust(observations: SiteObservations, modelled: np.ndarray, fit: np.ndarray, fit_offsets: bool, min_pairs: int) -> np.ndarray:
    """Every configuration with its sensor offsets, fitted on a subset, added; the array itself when offsets are off."""
    if not fit_offsets:
        return modelled
    return np.stack([row + fit_sensor_offsets(observations, row, fit, min_pairs)[0] for row in modelled])


def _score(observations: SiteObservations, modelled: np.ndarray, keep: np.ndarray) -> dict:
    """Scores over a subset of the observations, the rest masked out."""
    masked = np.full(observations.n_points, np.nan)
    masked[keep] = modelled[keep]
    return score_configuration(observations, masked)


def _choose(observations: SiteObservations, modelled: np.ndarray, keep: np.ndarray, objective: str) -> int:
    """The configuration with the best objective over a subset; the earliest on a tie."""
    values = [compute_objective_value(_score(observations, row, keep), objective) for row in modelled]
    return int(np.argmax(values))


def t1():
    """Two configurations, each right in one half of the record: in-sample picks the better overall, each fold picks
    the one that fits the other half, and the pooled held-out error is the worse of the two everywhere."""
    days = np.arange("2024-01-01", "2024-01-09", dtype="datetime64[D]")
    truth = np.array([0.10, 0.20, 0.30, 0.40, 0.15, 0.25, 0.35, 0.45])
    obs = SiteObservations((1, 1), days, [0] * 8, [0] * 8, [0] * 8, ["a"], [0.0] * 8, [0.3] * 8, truth)
    early_right = truth + np.array([0, 0, 0, 0, 0.10, 0.10, 0.10, 0.10])
    late_right = truth + np.array([0.04, 0.04, 0.04, 0.04, 0, 0, 0, 0])
    result = cross_validate_grid(obs, np.stack([early_right, late_right]), n_folds=2, objective="rmse")
    assert result["in_sample"]["configuration"] == 1, "0.04 off in half the record beats 0.10 off in half"
    assert abs(result["in_sample"]["scores"]["rmse"] - 0.04 / np.sqrt(2)) < 1e-12
    first, second = result["folds"]
    assert (first["start"], first["end"], first["n"]) == ("2024-01-01", "2024-01-04", 4)
    assert first["configuration"] == 1 and second["configuration"] == 0, "each fold is chosen on the other half, where the other is exact"
    assert first["training"]["rmse"] < 1e-12 and abs(first["held_out"]["rmse"] - 0.04) < 1e-12
    assert second["training"]["rmse"] < 1e-12 and abs(second["held_out"]["rmse"] - 0.10) < 1e-12
    assert abs(result["held_out"]["rmse"] - np.sqrt((0.04**2 + 0.10**2) / 2)) < 1e-12 and result["held_out"]["n"] == 8
    assert result["held_out"]["rmse"] > result["in_sample"]["scores"]["rmse"], "held out is the honest, larger error"
    assert result["n_distinct_chosen"] == 2 and result["objective"] == "rmse" and result["fit_offsets"] is False and "sensors" not in result["in_sample"]
    try:
        cross_validate_grid(obs, early_right)
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a 1-D modelled array")


def t2():
    """With offsets, a configuration with the right dynamics and a constant error per sensor beats one at the right
    level with the wrong dynamics, in sample and held out; without offsets the choice goes the other way."""
    days = np.tile(np.arange("2024-01-01", "2024-01-09", dtype="datetime64[D]"), 2)
    station = [0] * 8 + [1] * 8
    wave = np.array([0.10, 0.20, 0.30, 0.20, 0.10, 0.20, 0.30, 0.20])
    truth = np.concatenate([wave, wave + 0.05])
    obs = SiteObservations((1, 2), days, [0] * 16, station, station, ["a", "b"], [0.0] * 16, [0.3] * 16, truth)
    right_dynamics = truth + np.repeat([0.15, -0.15], 8)
    right_level = np.full(16, truth.mean()) + np.tile([0.01, -0.01], 8)
    stacked = np.stack([right_dynamics, right_level])
    plain = cross_validate_grid(obs, stacked, n_folds=2, objective="rmse")
    assert plain["in_sample"]["configuration"] == 1, "0.15 off everywhere loses on level"
    fitted = cross_validate_grid(obs, stacked, n_folds=2, objective="rmse", fit_offsets=True, min_pairs=4)
    assert fitted["fit_offsets"] is True and fitted["in_sample"]["configuration"] == 0
    assert fitted["in_sample"]["scores"]["rmse"] < 1e-12 and abs(fitted["in_sample"]["unadjusted"]["rmse"] - 0.15) < 1e-12
    assert np.allclose([s["offset"] for s in fitted["in_sample"]["sensors"]], [-0.15, 0.15])
    assert [f["configuration"] for f in fitted["folds"]] == [0, 0] and fitted["held_out"]["rmse"] < 1e-12, "offsets from one half hold on the other"
    scarce = cross_validate_grid(obs, stacked, n_folds=2, objective="rmse", fit_offsets=True, min_pairs=5)
    assert scarce["in_sample"]["configuration"] == 0 and abs(scarce["held_out"]["rmse"] - plain["held_out"]["rmse"]) < 1e-12, "four training pairs per sensor are too few, so held out is unadjusted"


def t():
    t1()
    t2()
