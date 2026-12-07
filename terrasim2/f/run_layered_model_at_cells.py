import numpy as np
import numpy.typing as npt

from terrasim2.f.get_values_on_cells import get_values_on_cells
from terrasim2.f.step_layered_bucket_model import step_layered_bucket_model
from terrasim2.k.layered_bucket_params import LayeredBucketParams
from terrasim2.k.model_inputs import ModelInputs
from terrasim2.k.soil_column import SoilColumn
from terrasim2.k.terrain_derivatives import TerrainDerivatives


def run_layered_model_at_cells(
    inputs: ModelInputs,
    soil_column: SoilColumn,
    moisture: np.ndarray,
    params: LayeredBucketParams,
    row: npt.ArrayLike,
    col: npt.ArrayLike,
) -> np.ndarray:
    """Run the layered bucket step over the whole series and keep each layer's moisture at chosen cells.

    The counterpart of ``run_model_at_cells`` for a state with layers:
    each day the rain and reference evapotranspiration are laid onto the
    cells, the demand scaled by ``inputs.demand_factor`` where the inputs
    carry one, and ``step_layered_bucket_model`` advances every layer of
    every cell. The run stores and the service hold one moisture per
    cell and do not yet carry layers, so a layered run is read this way.

    Parameters
    ----------
    inputs : ModelInputs
        The grid, forcing and latitude. Its own ``grid.moisture`` and
        root depth are not used.
    soil_column : SoilColumn
        The soil's layers on the inputs' grid.
    moisture : ndarray (L, rows, cols), millimetres (mm)
        Water per layer at the start. Not changed.
    params : LayeredBucketParams
    row, col : array_like of int, dimensionless
        The cells to keep, length K, within the grid.

    Returns
    -------
    ndarray (T, L, K), millimetres (mm)
        Moisture per layer at the end of every day at each kept cell.
    """
    row = np.asarray(row, dtype=np.int64)
    col = np.asarray(col, dtype=np.int64)
    rows, cols = inputs.grid.shape
    if soil_column.shape != inputs.grid.shape:
        raise ValueError(f"the column's shape {soil_column.shape} is not the grid's {inputs.grid.shape}")
    if row.ndim != 1 or row.shape != col.shape:
        raise ValueError("row and col must be 1-D and the same length")
    if np.any(row < 0) or np.any(row >= rows) or np.any(col < 0) or np.any(col >= cols):
        raise ValueError(f"every cell must lie within the grid shape {inputs.grid.shape}")
    derivatives = TerrainDerivatives(inputs.grid, inputs.latitude)
    state = np.array(moisture, dtype=np.float64)
    kept = np.empty((inputs.n_days, soil_column.n_layers, row.size), dtype=np.float64)
    for t in range(inputs.n_days):
        rain_today = get_values_on_cells(inputs.cell_map, inputs.rain, t)
        pet_today = get_values_on_cells(inputs.cell_map, inputs.pet, t)
        if inputs.demand_factor is not None:
            pet_today = pet_today * inputs.demand_factor
        state, _ = step_layered_bucket_model(state, soil_column, rain_today, pet_today, derivatives, params)
        kept[t] = state[:, row, col]
    return kept


def t():
    """With one layer it is run_model_at_cells with the subsurface step, bit for bit; with the soil's own layers the
    columns stay within their capacity, the layers differ, and the start state is left alone."""
    from pathlib import Path

    from terrasim2.f.load_model_inputs import load_model_inputs
    from terrasim2.f.run_model_at_cells import run_model_at_cells
    from terrasim2.f.step_subsurface_bucket_model import step_subsurface_bucket_model
    from terrasim2.k.subsurface_bucket_params import SubsurfaceBucketParams

    folder = Path(__file__).resolve().parents[2] / "data" / "dev_sites" / "example" / "model_inputs"
    single, layered = load_model_inputs(folder), load_model_inputs(folder)
    hydraulics = single.soil.compute_hydraulics(single.root_depth)
    hydraulics.capacity = single.grid.capacity
    single.grid.moisture[:] = 0.5 * single.grid.capacity
    row, col = np.array([0, 3, single.grid.shape[0] - 1]), np.array([0, 5, single.grid.shape[1] - 1])
    settings = dict(percolation_fraction=0.01, aspect_strength=1.0)
    expected = run_model_at_cells(step_subsurface_bucket_model, single, SubsurfaceBucketParams(**settings), row, col)
    one = run_layered_model_at_cells(layered, SoilColumn.from_hydraulics(hydraulics), 0.5 * hydraulics.capacity[None], LayeredBucketParams(**settings), row, col)
    assert one.shape == (layered.n_days, 1, 3) and np.array_equal(one[:, 0], expected, equal_nan=True)
    column = layered.soil.compute_column(0.6)
    start = 0.5 * column.capacity
    before = start.copy()
    kept = run_layered_model_at_cells(layered, column, start, LayeredBucketParams(**settings), row, col)
    assert kept.shape == (layered.n_days, column.n_layers, 3) and column.n_layers == 4
    assert np.array_equal(start, before, equal_nan=True)
    finite = np.isfinite(kept)
    assert finite.any() and np.all(kept[finite] >= -1e-9)
    assert np.all((kept <= column.total_capacity[:, row, col][None] + 1e-6) | ~finite)
    assert not np.allclose(kept[-1, 0], kept[-1, -1], equal_nan=True), "the surface layer and the deepest end the month differently"
    try:
        run_layered_model_at_cells(layered, column, start, LayeredBucketParams(), [layered.grid.shape[0]], [0])
    except ValueError as err:
        assert "grid" in str(err)
    else:
        raise AssertionError("expected ValueError for a cell outside the grid")
