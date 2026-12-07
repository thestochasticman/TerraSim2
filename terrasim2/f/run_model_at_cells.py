from typing import Any

import numpy as np
import numpy.typing as npt

from terrasim2.f.run_model import _build_hydraulics, _step_day
from terrasim2.k.model_inputs import ModelInputs
from terrasim2.k.step_function import StepFunction
from terrasim2.k.terrain_derivatives import TerrainDerivatives


def run_model_at_cells(
    step: StepFunction,
    inputs: ModelInputs,
    params: Any,
    row: npt.ArrayLike,
    col: npt.ArrayLike,
) -> np.ndarray:
    """Run a process step over the whole series and keep the moisture at chosen cells only.

    The same days, forcing, hydraulics and derivatives as ``run_model``,
    so the values equal ``run_model``'s history read at those cells. The
    whole grid is still stepped, since cells exchange water; only what is
    kept differs. A calibration reads a run at a few observed cells, and
    keeping those alone makes a run's memory independent of the grid's
    size and the series' length.

    Parameters
    ----------
    step : StepFunction
    inputs : ModelInputs
        ``inputs.grid.moisture`` is the initial state and is updated in place.
    params : Any
        Passed through to ``step``.
    row, col : array_like of int, dimensionless
        The cells to keep, length K, within the grid.

    Returns
    -------
    ndarray (T, K), millimetres (mm)
        Moisture at the end of every day at each kept cell.
    """
    row = np.asarray(row, dtype=np.int64)
    col = np.asarray(col, dtype=np.int64)
    rows, cols = inputs.grid.shape
    if row.ndim != 1 or row.shape != col.shape:
        raise ValueError("row and col must be 1-D and the same length")
    if np.any(row < 0) or np.any(row >= rows) or np.any(col < 0) or np.any(col >= cols):
        raise ValueError(f"every cell must lie within the grid shape {inputs.grid.shape}")
    derivatives = TerrainDerivatives(inputs.grid, inputs.latitude)
    hydraulics = _build_hydraulics(inputs)
    kept = np.empty((inputs.n_days, row.size), dtype=np.float64)
    for t in range(inputs.n_days):
        _step_day(step, inputs, hydraulics, derivatives, params, t)
        kept[t] = inputs.grid.moisture[row, col]
    return kept


def t():
    """On a real site with the subsurface step, the kept cells equal the full history read at them; cells outside the grid are refused."""
    from pathlib import Path

    from terrasim2.f.load_model_inputs import load_model_inputs
    from terrasim2.f.run_model import run_model
    from terrasim2.f.step_subsurface_bucket_model import step_subsurface_bucket_model
    from terrasim2.k.run_store_params import RunStoreParams
    from terrasim2.k.subsurface_bucket_params import SubsurfaceBucketParams

    folder = Path(__file__).resolve().parents[2] / "data" / "dev_sites" / "example" / "model_inputs"
    params = SubsurfaceBucketParams(percolation_fraction=0.01, aspect_strength=1.0)
    a, b = load_model_inputs(folder), load_model_inputs(folder)
    a.grid.moisture[:] = 0.5 * a.grid.capacity
    b.grid.moisture[:] = 0.5 * b.grid.capacity
    full = run_model(step_subsurface_bucket_model, a, params, store_params=RunStoreParams(record_fluxes=False))
    row, col = np.array([0, 3, 3, a.grid.shape[0] - 1]), np.array([0, 5, 5, a.grid.shape[1] - 1])
    kept = run_model_at_cells(step_subsurface_bucket_model, b, params, row, col)
    assert kept.shape == (a.n_days, 4)
    assert np.array_equal(kept, full.moisture_history[:, row, col], equal_nan=True)
    assert np.array_equal(b.grid.moisture, a.grid.moisture, equal_nan=True), "the grid ends where the full run ends"
    try:
        run_model_at_cells(step_subsurface_bucket_model, b, params, [a.grid.shape[0]], [0])
    except ValueError as err:
        assert "grid" in str(err)
    else:
        raise AssertionError("expected ValueError for a cell outside the grid")
