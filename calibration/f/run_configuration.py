from pathlib import Path

import numpy as np

from app.api.f.build_step_params import build_step_params
from app.api.f.execute_run import STEPS
from app.api.f.prepare_inputs import prepare_inputs
from app.api.k.run_request import RunRequest
from calibration.f.compute_initial_moisture import compute_initial_moisture
from terrasim2.f.run_model_at_cells import run_model_at_cells
from terrasim2.k.site_observations import SiteObservations


def run_configuration(request: RunRequest, observations: SiteObservations, inputs_folder: Path) -> np.ndarray:
    """Run one configuration of a site and read it at every observation.

    The inputs are prepared as the service prepares them for the request,
    the start state is set from the first survey date
    (``compute_initial_moisture``; the request's ``initial_fullness`` is
    not used), the requested step is run over the whole series keeping
    only the observed cells, and each observation gets the run's content
    over the root depth on its date at its cell: wilting point plus the
    stored water over the depth, as ``compute_water_content``.

    Parameters
    ----------
    request : RunRequest
        The step and its settings, at the root depth to compare at.
    observations : SiteObservations
        On the site's grid.
    inputs_folder : Path
        The site's prepared ``model_inputs`` folder, with soil layers.

    Returns
    -------
    ndarray (N,), m3 m-3
        The modelled content per observation; NaN where the observation's
        date is outside the run or the soil at its cell is unknown.
    """
    inputs = prepare_inputs(request, inputs_folder)
    if inputs.soil is None:
        raise ValueError(f"{inputs_folder} carries no soil layers, so a run cannot be read as a water content")
    if observations.shape != inputs.grid.shape:
        raise ValueError(f"observations on {observations.shape} do not sit on the site's grid {inputs.grid.shape}")
    hydraulics = inputs.soil.compute_hydraulics(inputs.root_depth)
    hydraulics.capacity = inputs.grid.capacity
    inputs.grid.moisture[:] = compute_initial_moisture(observations, hydraulics)
    flat = np.unique(observations.row * inputs.grid.shape[1] + observations.col)
    row, col = np.divmod(flat, inputs.grid.shape[1])
    step, _ = STEPS[request.step]
    moisture = run_model_at_cells(step, inputs, build_step_params(request), row, col)
    dates = np.asarray(inputs.dates, dtype="datetime64[D]")
    day = np.searchsorted(dates, observations.dates)
    found = (day < dates.size) & (dates[np.minimum(day, dates.size - 1)] == observations.dates)
    cell = np.searchsorted(flat, observations.row * inputs.grid.shape[1] + observations.col)
    depth = hydraulics.root_depth[row, col] if isinstance(hydraulics.root_depth, np.ndarray) else hydraulics.root_depth
    content = hydraulics.theta_wp[row, col] + moisture / (depth * 1000.0)
    modelled = np.full(observations.n_points, np.nan)
    modelled[found] = content[day[found], cell[found]]
    return modelled


def t():
    """Reproduces the recorded Tarrawarra row, and equals a full run paired the usual way."""
    from app.api.f.find_inputs import find_inputs
    from app.api.f.find_observations import find_observations
    from terrasim2.f.load_site_observations import load_site_observations
    from terrasim2.f.pair_run_with_observations import pair_run_with_observations
    from terrasim2.f.run_model import run_model
    from terrasim2.f.score_pairs import score_pairs
    from terrasim2.k.run_store_params import RunStoreParams

    observations = load_site_observations(find_observations("tarrawarra"))
    request = RunRequest(stub="tarrawarra", step="subsurface", root_depth=0.3, percolation_fraction=0.01, aspect_strength=2)
    modelled = run_configuration(request, observations, find_inputs("tarrawarra"))
    scores = score_pairs(observations.vwc, modelled)
    recorded = {"bias": 0.001, "rmse": 0.060, "r": 0.772, "nse": 0.588, "kge": 0.732}
    assert scores["n"] == observations.n_points == 8644
    for name, value in recorded.items():
        assert abs(scores[name] - value) < 6e-4, f"docs/evaluation.md records {name} {value}, got {scores[name]}"
    inputs = prepare_inputs(request, find_inputs("tarrawarra"))
    hydraulics = inputs.soil.compute_hydraulics(inputs.root_depth)
    inputs.grid.moisture[:] = compute_initial_moisture(observations, hydraulics)
    full = run_model(STEPS["subsurface"][0], inputs, build_step_params(request), store_params=RunStoreParams(record_fluxes=False))
    assert np.allclose(modelled, pair_run_with_observations(full, observations, hydraulics), equal_nan=True, atol=1e-12)
    treed = run_configuration(RunRequest(stub="tarrawarra", root_depth=0.3, tree_root_depth=1.0), observations, find_inputs("tarrawarra"))
    assert np.isfinite(treed).all(), "a root depth field is read cell by cell"
