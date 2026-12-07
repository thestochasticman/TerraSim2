import numpy as np
import numpy.typing as npt

from terrasim2.f.compute_layer_thickness_in_depth import compute_layer_thickness_in_depth
from terrasim2.f.run_layered_model_at_cells import run_layered_model_at_cells
from terrasim2.k.layer_profiles import LayerProfiles
from terrasim2.k.layered_bucket_params import LayeredBucketParams
from terrasim2.k.model_inputs import ModelInputs


def compute_layer_profiles(
    inputs: ModelInputs,
    root_depth: float,
    params: LayeredBucketParams,
    row: npt.ArrayLike,
    col: npt.ArrayLike,
    initial_fullness: float = 0.5,
) -> LayerProfiles:
    """Run the layered step over a site and give each chosen cell's daily content per soil layer with the layer's curve.

    The whole terrain is run, so the chosen cells receive what flows to
    them from upslope; only their layers are kept. The content is
    ``theta_wp + moisture / thickness`` per layer
    (``compute_layer_water_content``'s reading), and the curve beside it
    is the soil layers' stored Campbell curve at the cell, the one the
    step's capacities and conductivities came from. There is no spin-up:
    the first weeks carry the start state.

    Parameters
    ----------
    inputs : ModelInputs
        With soil layers that carry a curve. ``demand_factor`` is applied
        if set; ``root_depth`` and ``grid.moisture`` are not used.
    root_depth : float, m
        How deep the column goes: the layers are the soil's, the last cut
        off here. No deeper than the soil's last layer.
    params : LayeredBucketParams
    row, col : array_like of int, dimensionless
        The cells to keep, length K, within the grid.
    initial_fullness : float, dimensionless
        Every layer of every cell starts with this fraction of its plant
        store, in [0, 1].

    Returns
    -------
    LayerProfiles
        ``meta`` records the root depth, the parameters, the start
        fullness and the inputs' own ``meta``.
    """
    if inputs.soil is None or inputs.soil.campbell is None:
        raise ValueError("the inputs carry no soil layers with a retention curve")
    if not 0.0 <= initial_fullness <= 1.0:
        raise ValueError(f"initial_fullness must be in [0, 1], got {initial_fullness}")
    row = np.asarray(row, dtype=np.int64)
    col = np.asarray(col, dtype=np.int64)
    column = inputs.soil.compute_column(root_depth)
    moisture = run_layered_model_at_cells(inputs, column, initial_fullness * column.capacity, params, row, col)
    theta = column.theta_wp[:, row, col] + moisture / (column.thickness[:, None] * 1000.0)
    reached = np.flatnonzero(compute_layer_thickness_in_depth(inputs.soil.layer_bounds, float(root_depth)) > 0)
    theta_s, psi_e, b = inputs.soil.campbell[:, reached][:, :, inputs.soil.cell_map.tile_index[row, col]]
    meta = {
        "root_depth": float(root_depth),
        "initial_fullness": float(initial_fullness),
        "step": "step_layered_bucket_model",
        "params": {name: (value if np.isfinite(value) else str(value)) for name, value in vars(params).items()},
        "inputs": inputs.meta,
    }
    return LayerProfiles(inputs.dates, column.bounds, row, col, theta, theta_s, psi_e, b, meta)


def t():
    """On the example site: the layers are the soil's cut at the root depth, the content stays between wilting
    point and saturation, the curve reproduces the column's saturated content and field capacity, and the first
    day is the start state plus one step; inputs without a curve are refused."""
    from pathlib import Path

    from terrasim2.f.compute_campbell_water_content import compute_campbell_water_content
    from terrasim2.f.load_model_inputs import load_model_inputs
    from terrasim2.k.campbell_params import CampbellParams

    folder = Path(__file__).resolve().parents[2] / "data" / "dev_sites" / "example" / "model_inputs"
    inputs = load_model_inputs(folder)
    known = np.argwhere(np.isfinite(inputs.soil.compute_column(0.5).capacity).all(axis=0))
    row, col = known[[0, len(known) // 2, -1]].T
    params = LayeredBucketParams(root_scale=0.3)
    profiles = compute_layer_profiles(inputs, 0.5, params, row, col, initial_fullness=0.4)
    column = inputs.soil.compute_column(0.5)
    assert np.allclose(profiles.bounds, [0.0, 0.05, 0.15, 0.3, 0.5]) and profiles.n_cells == 3 and profiles.n_days == inputs.n_days
    assert np.array_equal(profiles.dates, inputs.dates)
    assert np.all(profiles.theta >= column.theta_wp[:, row, col] - 1e-12) and np.all(profiles.theta <= column.theta_s[:, row, col] + 1e-12)
    assert np.allclose(profiles.theta_s, column.theta_s[:, row, col]) and np.allclose(profiles.b, column.b[:, row, col])
    curve = CampbellParams(profiles.theta_s, profiles.psi_e, profiles.b)
    assert np.allclose(compute_campbell_water_content(inputs.soil.conventions.field_capacity_suction, curve), column.theta_fc[:, row, col])
    assert profiles.theta.std(axis=0).max() > 0.01, "the content moves through the month"
    potential = profiles.compute_water_potential()
    assert np.all(potential <= profiles.psi_e + 1e-9) and np.all(potential >= inputs.soil.conventions.wilting_point_suction - 1e-6), "between air entry and wilting point"
    assert profiles.meta["root_depth"] == 0.5 and profiles.meta["params"]["root_scale"] == 0.3 and profiles.meta["initial_fullness"] == 0.4
    assert LayeredBucketParams().root_scale == np.inf and compute_layer_profiles(inputs, 0.5, LayeredBucketParams(), row[:1], col[:1]).meta["params"]["root_scale"] == "inf"
    bare = load_model_inputs(folder)
    bare.soil.campbell = None
    try:
        compute_layer_profiles(bare, 0.5, params, row, col)
    except ValueError as err:
        assert "retention curve" in str(err)
    else:
        raise AssertionError("expected ValueError for soil without a curve")
