from pathlib import Path

import numpy as np

from app.api.f.compute_demand_factor import compute_demand_factor
from app.api.f.compute_root_depth_field import compute_root_depth_field
from app.api.k.run_request import RunRequest
from terrasim2.f.load_model_inputs import load_model_inputs
from terrasim2.k.model_inputs import ModelInputs


def prepare_inputs(request: RunRequest, inputs_folder: Path) -> ModelInputs:
    """Load a site's inputs as a request asks for them, ready to run.

    The inputs are read at the request's root depth, so the capacity and
    the soil hydraulics agree. The depth is one value, or a field by
    vegetation class when the request names a tree depth and the site
    folder beside the inputs holds a map; the demand factor likewise
    follows the map's cover when the request gives a cover strength. The
    start state is the request's ``initial_fullness`` of each cell's
    capacity.

    Parameters
    ----------
    request : RunRequest
    inputs_folder : Path
        A prepared ``model_inputs`` folder, inside its site's folder.

    Returns
    -------
    ModelInputs
        A fresh object each call; running it changes its moisture.
    """
    inputs = load_model_inputs(inputs_folder)
    roots = (Path(inputs_folder).parents[1],)
    if inputs.soil is not None:
        depth = compute_root_depth_field(request, roots)
        inputs.grid.capacity = inputs.soil.compute_capacity(depth)
        inputs.root_depth = depth
    inputs.demand_factor = compute_demand_factor(request, roots)
    inputs.grid.moisture[:] = request.initial_fullness * inputs.grid.capacity
    return inputs


def t():
    """The root depth, tree depth, cover strength and start fullness of a request each reach the inputs."""
    from app.api.f.find_inputs import find_inputs

    treed = prepare_inputs(RunRequest(stub="tarrawarra", root_depth=0.3, tree_root_depth=1.0), find_inputs("tarrawarra"))
    assert isinstance(treed.root_depth, np.ndarray) and set(np.unique(treed.root_depth)) == {0.3, 1.0}, "tree cells take the tree depth"
    assert np.nanmean(treed.grid.capacity[treed.root_depth == 1.0]) > np.nanmean(treed.grid.capacity[treed.root_depth == 0.3])
    assert treed.demand_factor is None, "no cover strength, the reference demand"
    covered = prepare_inputs(RunRequest(stub="tarrawarra", cover_strength=1.0), find_inputs("tarrawarra"))
    assert covered.demand_factor is not None and covered.demand_factor.shape == covered.shape and abs(covered.demand_factor.mean() - 1.0) < 1e-6 and covered.demand_factor.min() > 0.2
    prepared = prepare_inputs(RunRequest(stub="example", root_depth=1.0, initial_fullness=0.25), find_inputs("example"))
    assert prepared.root_depth == 1.0, "the soil hydraulics must be built at the request's depth, not the manifest's"
    assert prepared.grid.capacity.mean() > 2 * np.load(find_inputs("example") / "capacity.npy").mean()
    assert np.allclose(prepared.grid.moisture, 0.25 * prepared.grid.capacity, equal_nan=True)
