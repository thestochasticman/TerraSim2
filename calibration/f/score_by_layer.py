import numpy as np

from calibration.f.score_configuration import score_configuration
from terrasim2.k.site_observations import SiteObservations


def score_by_layer(observations: SiteObservations, modelled: np.ndarray) -> list[dict]:
    """One configuration's scores at each observed depth interval, shallowest first.

    Parameters
    ----------
    observations : SiteObservations
    modelled : ndarray (N,), m3 m-3
        The run at each observation.

    Returns
    -------
    list of dict
        Per distinct depth interval, ordered by top then bottom:
        ``depth_top`` and ``depth_bottom`` (m) and ``scores``, as
        ``score_configuration`` gives them for that interval's observations.
    """
    modelled = np.asarray(modelled, dtype=np.float64)
    if modelled.shape != (observations.n_points,):
        raise ValueError(f"modelled must have shape ({observations.n_points},), got {modelled.shape}")
    intervals = np.unique(np.stack([observations.depth_top, observations.depth_bottom], axis=1), axis=0)
    layers = []
    for top, bottom in intervals:
        masked = np.where((observations.depth_top == top) & (observations.depth_bottom == bottom), modelled, np.nan)
        layers.append({"depth_top": float(top), "depth_bottom": float(bottom), "scores": score_configuration(observations, masked)})
    return layers


def t():
    """Two depths, one modelled exactly and one 0.1 too wet: each interval gets its own scores, shallowest first."""
    obs = SiteObservations((1, 1), ["2024-01-01", "2024-01-02"] * 2, [0] * 4, [0] * 4, [0] * 4, ["a"], [0.3, 0.3, 0.0, 0.0], [0.6, 0.6, 0.3, 0.3], [0.2, 0.3, 0.1, 0.2])
    layers = score_by_layer(obs, np.array([0.3, 0.4, 0.1, 0.2]))
    assert [(layer["depth_top"], layer["depth_bottom"]) for layer in layers] == [(0.0, 0.3), (0.3, 0.6)]
    assert layers[0]["scores"]["n"] == 2 and layers[0]["scores"]["rmse"] == 0.0
    assert abs(layers[1]["scores"]["bias"] - 0.1) < 1e-12 and layers[1]["scores"]["n"] == 2
    try:
        score_by_layer(obs, np.zeros(3))
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a modelled array of the wrong length")
