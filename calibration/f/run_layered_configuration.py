import math
from pathlib import Path

import numpy as np

from app.api.f.prepare_inputs import prepare_inputs
from app.api.k.run_request import RunRequest
from terrasim2.f.compute_interval_water_content import compute_interval_water_content
from terrasim2.f.compute_layer_water_content import compute_layer_water_content
from terrasim2.f.run_layered_model_at_cells import run_layered_model_at_cells
from terrasim2.k.layered_bucket_params import LayeredBucketParams
from terrasim2.k.site_observations import SiteObservations


def run_layered_configuration(request: RunRequest, observations: SiteObservations, inputs_folder: Path, root_scale: float = math.inf, evaporation_depth: float = 0.0, redistribution_multiplier: float = 0.0) -> np.ndarray:
    """Run one configuration of the layered step at a site and read it at every observation, over the observation's own depths.

    The counterpart of ``run_configuration`` for the layered step. The
    request gives the root depth, the cover strength and the settings the
    layered step shares with the subsurface step; its ``step`` is not
    used. Every layer starts at the mean content observed on the first
    survey date, kept between empty and saturated. Each observation gets
    the run's content over its own depth interval on its date at its
    cell (``compute_interval_water_content``), so probes at different
    depths are each compared with the layers they sense.

    Parameters
    ----------
    request : RunRequest
        With one root depth (no ``tree_root_depth``), no deeper than the soil's layers.
    observations : SiteObservations
        On the site's grid.
    inputs_folder : Path
        The site's prepared ``model_inputs`` folder, with soil layers.
    root_scale : float, m
        ``LayeredBucketParams.root_scale``.
    evaporation_depth : float, m
        ``LayeredBucketParams.evaporation_depth``.
    redistribution_multiplier : float, dimensionless
        ``LayeredBucketParams.redistribution_multiplier``.

    Returns
    -------
    ndarray (N,), m3 m-3
        The modelled content per observation; NaN where the observation's
        date is outside the run, its interval lies below the root depth,
        or the soil at its cell is unknown.
    """
    if request.tree_root_depth is not None:
        raise ValueError("the layered step takes one root depth; tree_root_depth is not supported")
    inputs = prepare_inputs(request, inputs_folder)
    if inputs.soil is None:
        raise ValueError(f"{inputs_folder} carries no soil layers")
    if observations.shape != inputs.grid.shape:
        raise ValueError(f"observations on {observations.shape} do not sit on the site's grid {inputs.grid.shape}")
    column = inputs.soil.compute_column(request.root_depth)
    mean_content = observations.vwc[observations.dates == observations.dates.min()].mean()
    start = np.clip((mean_content - column.theta_wp) * column.thickness[:, None, None] * 1000.0, 0.0, column.total_capacity)
    params = LayeredBucketParams(
        stress_exponent=request.stress_exponent,
        percolation_fraction=request.percolation_fraction,
        rain_hours=request.rain_hours,
        lateral_multiplier=request.lateral_multiplier,
        aspect_strength=request.aspect_strength,
        root_scale=root_scale,
        evaporation_depth=evaporation_depth,
        redistribution_multiplier=redistribution_multiplier,
    )
    n_cols = inputs.grid.shape[1]
    flat = np.unique(observations.row * n_cols + observations.col)
    row, col = np.divmod(flat, n_cols)
    moisture = run_layered_model_at_cells(inputs, column, start, params, row, col)
    at_cells = lambda field: field[:, row, col]  # noqa: E731
    content = at_cells(column.theta_wp)[None] + moisture / (column.thickness[None, :, None] * 1000.0)
    dates = np.asarray(inputs.dates, dtype="datetime64[D]")
    day = np.searchsorted(dates, observations.dates)
    found = (day < dates.size) & (dates[np.minimum(day, dates.size - 1)] == observations.dates)
    cell = np.searchsorted(flat, observations.row * n_cols + observations.col)
    modelled = np.full(observations.n_points, np.nan)
    intervals = np.unique(np.stack([observations.depth_top, observations.depth_bottom], axis=1), axis=0)
    for top, bottom in intervals:
        here = found & (observations.depth_top == top) & (observations.depth_bottom == bottom)
        over_interval = compute_interval_water_content(content, column.bounds, float(top), float(bottom), axis=1)
        modelled[here] = over_interval[day[here], cell[here]]
    return modelled


def t():
    """At 0.05 m, one soil layer, it is run_configuration with the subsurface step; at 0.9 m at MRI each probe depth
    reads its own layers, so depths differ at one station on one day, and a probe below the roots is NaN."""
    from app.api.f.find_inputs import find_inputs
    from app.api.f.find_observations import find_observations
    from calibration.f.run_configuration import run_configuration
    from calibration.f.select_observations import select_observations
    from calibration.k.scoring_target import ScoringTarget
    from terrasim2.f.load_site_observations import load_site_observations

    tarrawarra = load_site_observations(find_observations("tarrawarra"))
    request = RunRequest(stub="tarrawarra", step="subsurface", root_depth=0.05, percolation_fraction=0.01, aspect_strength=2)
    single = run_configuration(request, tarrawarra, find_inputs("tarrawarra"))
    layered = run_layered_configuration(request, tarrawarra, find_inputs("tarrawarra"))
    assert np.allclose(layered, single, equal_nan=True, atol=1e-9), "one layer, the same model"
    example = find_inputs("example")
    from terrasim2.f.load_model_inputs import load_model_inputs

    inputs = load_model_inputs(example)
    days = [str(inputs.dates[5]), str(inputs.dates[5]), str(inputs.dates[5]), str(inputs.dates[20])]
    obs = SiteObservations(inputs.grid.shape, days, [2, 2, 2, 2], [3, 3, 3, 3], [0, 0, 0, 0], ["a"], [0.0, 0.3, 0.9, 0.0], [0.05, 0.6, 1.2, 0.05], [0.2, 0.2, 0.2, 0.2])
    deep = run_layered_configuration(RunRequest(stub="example", root_depth=0.9), obs, example, root_scale=0.2)
    assert np.isfinite(deep[[0, 1, 3]]).all() and np.isnan(deep[2]), "0.9 to 1.2 m lies below the roots"
    assert deep[0] != deep[1], "the surface and 0.3 to 0.6 m read different layers"
    assert deep[0] != deep[3], "and the surface changes over fifteen days"
    drying = run_layered_configuration(RunRequest(stub="example", root_depth=0.9), obs, example, root_scale=0.2, evaporation_depth=0.1)
    assert drying[0] < deep[0] and drying[3] < deep[3], "an evaporation depth dries the surface further"
    moving = run_layered_configuration(RunRequest(stub="example", root_depth=0.9), obs, example, root_scale=0.2, redistribution_multiplier=1.0)
    assert np.isfinite(moving[[0, 1, 3]]).all() and not np.allclose(moving[[0, 1, 3]], deep[[0, 1, 3]]), "redistribution between layers changes what the probes read"
    try:
        run_layered_configuration(RunRequest(stub="example", tree_root_depth=1.0), obs, example)
    except ValueError as err:
        assert "tree_root_depth" in str(err)
    else:
        raise AssertionError("expected ValueError for a tree root depth")
    assert isinstance(select_observations(obs, ScoringTarget("example", 0.9, ((0.0, 0.05),))), SiteObservations)
