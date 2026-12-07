import math

# Scores where larger is better, and where smaller is better; bias is better the nearer zero.
HIGHER_IS_BETTER = ("r", "nse", "kge", "within_date_r", "per_station_r")
LOWER_IS_BETTER = ("rmse", "ubrmse")
OBJECTIVES = HIGHER_IS_BETTER + LOWER_IS_BETTER + ("bias",)


def compute_objective_value(scores: dict, objective: str) -> float:
    """One number to rank configurations by, larger always better.

    Parameters
    ----------
    scores : dict
        As ``score_configuration`` returns.
    objective : str
        One of ``OBJECTIVES``. ``r``, ``nse``, ``kge``, ``within_date_r``
        and ``per_station_r`` are used as they are; ``rmse`` and
        ``ubrmse`` are negated; ``bias`` becomes minus its magnitude.

    Returns
    -------
    float
        In the score's units, sign as described; minus infinity when the
        score is NaN, so an unscorable configuration is never chosen over
        a scorable one.
    """
    if objective not in OBJECTIVES:
        raise ValueError(f"objective must be one of {OBJECTIVES}, got {objective!r}")
    value = scores[objective]
    if math.isnan(value):
        return -math.inf
    return value if objective in HIGHER_IS_BETTER else -abs(value)


def t():
    """Efficiencies rank as they are, errors and bias rank by smallness, NaN ranks last, unknown names are refused."""
    scores = {"kge": 0.7, "rmse": 0.06, "bias": -0.02, "nse": float("nan")}
    assert compute_objective_value(scores, "kge") == 0.7 and compute_objective_value(scores, "rmse") == -0.06
    assert compute_objective_value(scores, "bias") == -0.02 and compute_objective_value({"bias": 0.02}, "bias") == -0.02
    assert compute_objective_value(scores, "nse") == -math.inf
    try:
        compute_objective_value(scores, "n")
    except ValueError as err:
        assert "objective" in str(err)
    else:
        raise AssertionError("expected ValueError for a name that is not an objective")
