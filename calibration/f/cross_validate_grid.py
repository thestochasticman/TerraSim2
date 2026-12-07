import numpy as np

from calibration.f.compute_objective_value import compute_objective_value
from calibration.f.score_configuration import score_configuration
from calibration.f.split_dates_into_folds import split_dates_into_folds
from terrasim2.k.site_observations import SiteObservations


def cross_validate_grid(observations: SiteObservations, modelled: np.ndarray, n_folds: int = 4, objective: str = "kge") -> dict:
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

    Returns
    -------
    dict
        ``objective``, ``n_folds``; ``in_sample`` with the chosen
        ``configuration`` (index into the first axis) and its ``scores``;
        ``folds``, one entry per period with ``start`` and ``end`` (ISO
        dates), ``n``, the ``configuration`` chosen without it, and that
        configuration's ``training`` and ``held_out`` scores;
        ``held_out``, the pooled scores; ``n_distinct_chosen``, how many
        different configurations the periods chose.
    """
    modelled = np.asarray(modelled, dtype=np.float64)
    if modelled.ndim != 2 or modelled.shape[1] != observations.n_points:
        raise ValueError(f"modelled must have shape (C, {observations.n_points}), got {modelled.shape}")
    fold = split_dates_into_folds(observations.dates, n_folds)
    everything = np.arange(observations.n_points)
    best = _choose(observations, modelled, everything, objective)
    pooled = np.full(observations.n_points, np.nan)
    folds = []
    for f in range(n_folds):
        held, training = np.flatnonzero(fold == f), np.flatnonzero(fold != f)
        chosen = _choose(observations, modelled, training, objective)
        pooled[held] = modelled[chosen, held]
        folds.append(
            {
                "start": str(observations.dates[held].min()),
                "end": str(observations.dates[held].max()),
                "n": int(held.size),
                "configuration": chosen,
                "training": _score(observations, modelled[chosen], training),
                "held_out": _score(observations, modelled[chosen], held),
            }
        )
    return {
        "objective": objective,
        "n_folds": n_folds,
        "in_sample": {"configuration": best, "scores": score_configuration(observations, modelled[best])},
        "folds": folds,
        "held_out": score_configuration(observations, pooled),
        "n_distinct_chosen": len({entry["configuration"] for entry in folds}),
    }


def _score(observations: SiteObservations, modelled: np.ndarray, keep: np.ndarray) -> dict:
    """Scores over a subset of the observations, the rest masked out."""
    masked = np.full(observations.n_points, np.nan)
    masked[keep] = modelled[keep]
    return score_configuration(observations, masked)


def _choose(observations: SiteObservations, modelled: np.ndarray, keep: np.ndarray, objective: str) -> int:
    """The configuration with the best objective over a subset; the earliest on a tie."""
    values = [compute_objective_value(_score(observations, row, keep), objective) for row in modelled]
    return int(np.argmax(values))


def t():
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
    assert result["n_distinct_chosen"] == 2 and result["objective"] == "rmse"
    try:
        cross_validate_grid(obs, early_right)
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a 1-D modelled array")
