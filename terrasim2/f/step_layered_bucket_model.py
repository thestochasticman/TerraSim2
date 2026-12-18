import numpy as np

from terrasim2.f.cascade_downhill import cascade_downhill
from terrasim2.f.compute_campbell_conductivity import compute_campbell_conductivity
from terrasim2.f.compute_dry_capacity import compute_dry_capacity
from terrasim2.f.compute_root_fractions import compute_root_fractions
from terrasim2.f.redistribute_layer_water import redistribute_layer_water
from terrasim2.k.layered_bucket_params import LayeredBucketParams
from terrasim2.k.soil_column import SoilColumn
from terrasim2.k.subsurface_bucket_flux import SubsurfaceBucketFlux
from terrasim2.k.terrain_derivatives import TerrainDerivatives

GRAVITY = 9.81
SECONDS_PER_DAY = 86400.0


def step_layered_bucket_model(
    moisture: np.ndarray,
    soil_column: SoilColumn,
    rain: np.ndarray,
    pet: np.ndarray,
    terrain_derivatives: TerrainDerivatives,
    params: LayeredBucketParams,
) -> tuple[np.ndarray, np.ndarray]:
    """One day of the subsurface bucket step with the root zone kept as a stack of soil layers.

    Each layer of each cell is the subsurface step's bucket: a plant
    store between wilting point and field capacity, which only
    evaporation empties, under a free store up to saturation, which
    drains. With one layer this is ``step_subsurface_bucket_model``
    exactly. In order:

    1. Rain infiltrates up to the room left in the whole column and up
       to the day's infiltration limit at the surface,
       ``K_s * g * rain_hours`` of the top layer; the rest is excess on
       the surface. What infiltrates fills the layers from the top, each
       to saturation before the next.
    2. Each layer's free store drains, at Campbell's conductivity for the
       layer's content. Along the slope, as in the subsurface step::

           lateral_flow = lateral_multiplier * K(theta) * g * slope * thickness / cell_size * seconds_per_day

       Downward into the layer below at ``K(theta) * g`` (gravity
       drainage under a unit gradient), up to the room that layer has
       once its own losses are taken. Out of the bottom layer at
       ``K(theta) * g * percolation_fraction``, the percolation. All are
       taken from the state after infiltration and capped at the free
       water, the lateral flow first.
    3. Excess and the column's lateral flow cascade from the ridges down,
       as in the subsurface step. What a cell takes in is shared among
       its layers in proportion to the room each has.
    4. With a ``redistribution_multiplier``, water moves between adjacent
       layers at whatever content they hold, by Darcy's law on their
       matric potentials and gravity (``redistribute_layer_water``):
       slow drainage below field capacity, and capillary rise into a
       drier layer above. Without one this is skipped and a layer below
       field capacity passes nothing on.
    5. Evaporation takes from each layer its share of the demand times
       ``(the layer's plant fullness) ** stress_exponent``, capped at
       what the layer holds. The shares are the roots' by depth
       (``compute_root_fractions`` with ``root_scale``); the demand is
       ``pet`` times ``solar_ratio ** aspect_strength``. A dry layer's
       share is not made up by the others. With an
       ``evaporation_depth``, the layers within it hold a dry store below
       wilting point as well (``compute_dry_capacity``), which the same
       demand empties: there the fullness is of the dry and plant stores
       together, so the layer goes on drying past wilting point towards
       air-dry. Its water is then negative, down to minus the dry store.

    Per column, ``new - old == infiltration + inflow - subsurface lateral
    flow - percolation - evaporation``, summed over the layers; drainage
    and redistribution between layers move water within the column and
    are in no flux.

    Parameters
    ----------
    moisture : ndarray (L, rows, cols), millimetres (mm)
        Water per layer at the start of the day, plant store plus free
        store, in [0, the layer's total capacity], counted from wilting
        point; down to minus the layer's dry store within
        ``evaporation_depth``. Layer 0 at the surface.
    soil_column : SoilColumn
        L layers on the terrain; with ``psi_e`` when
        ``redistribution_multiplier`` is not 0.
    rain : ndarray (rows, cols), millimetres (mm)
        Rain arriving during the day, non-negative.
    pet : ndarray (rows, cols), millimetres (mm)
        Reference evapotranspiration demand for the day, non-negative.
    terrain_derivatives : TerrainDerivatives
        Reads ``downstream``, ``flow_levels``, ``slope`` and the grid's cell
        size, and ``solar_ratio`` when ``aspect_strength`` is not 0.
    params : LayeredBucketParams

    Returns
    -------
    moisture : ndarray (L, rows, cols), mm
        Water per layer at the end of the day.
    fluxes : ndarray (7, rows, cols), mm
        Column totals, indexed by ``SubsurfaceBucketFlux``.
    """
    n_layers = soil_column.n_layers
    if moisture.shape != (n_layers, *soil_column.shape):
        raise ValueError(f"moisture must have shape {(n_layers, *soil_column.shape)}, got {moisture.shape}")
    capacity = soil_column.capacity
    total_capacity = soil_column.total_capacity
    thickness = soil_column.thickness
    surface_shape = soil_column.shape
    limit = np.nan_to_num(soil_column.k_sat[0]) * GRAVITY * params.rain_hours * 3600.0

    column_room = (total_capacity - moisture).sum(axis=0) if n_layers > 1 else total_capacity[0] - moisture[0]
    infiltration = np.minimum(np.minimum(rain, column_room), limit)
    excess = (rain - infiltration).ravel()
    total = np.empty_like(moisture, dtype=np.float64)
    arriving = infiltration
    for layer in range(n_layers):
        taken = np.minimum(arriving, total_capacity[layer] - moisture[layer]) if layer < n_layers - 1 else arriving
        total[layer] = moisture[layer] + taken
        arriving = arriving - taken

    free = np.maximum(total - capacity, 0.0)
    lateral_flow = np.empty_like(total)
    downward = np.empty_like(total)
    for layer in range(n_layers - 1, -1, -1):
        theta = soil_column.theta_fc[layer] + free[layer] / (thickness[layer] * 1000.0)
        conductivity = compute_campbell_conductivity(np.nan_to_num(theta), np.nan_to_num(soil_column.theta_s[layer], nan=1.0), np.nan_to_num(soil_column.b[layer], nan=1.0), np.nan_to_num(soil_column.k_sat[layer]))
        lateral_flow[layer] = np.minimum(params.lateral_multiplier * conductivity * GRAVITY * terrain_derivatives.slope * thickness[layer] / terrain_derivatives.grid.cell_size * SECONDS_PER_DAY, free[layer])
        if layer == n_layers - 1:
            downward[layer] = np.minimum(conductivity * GRAVITY * params.percolation_fraction * SECONDS_PER_DAY, free[layer] - lateral_flow[layer])
        else:
            below = layer + 1
            room_below = total_capacity[below] - (total[below] - lateral_flow[below] - downward[below])
            downward[layer] = np.minimum(np.minimum(conductivity * GRAVITY * SECONDS_PER_DAY, free[layer] - lateral_flow[layer]), room_below)
    percolation = downward[-1]
    total = total - lateral_flow - downward
    total[1:] += downward[:-1]

    layer_room = total_capacity - total
    room = layer_room.sum(axis=0) if n_layers > 1 else layer_room[0]
    column_lateral = lateral_flow.sum(axis=0) if n_layers > 1 else lateral_flow[0]
    remaining_limit = (limit - infiltration).ravel()
    cells, bounds = terrain_derivatives.flow_levels
    inflow, surface_flow, runoff = cascade_downhill(excess, column_lateral.ravel(), room.ravel(), remaining_limit, terrain_derivatives.downstream.ravel(), cells, bounds)
    inflow = inflow.reshape(surface_shape)
    if n_layers == 1:
        total[0] = total[0] + inflow
    else:
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.where(room > 0, layer_room / room, 0.0)
        total = total + inflow * share
    if params.redistribution_multiplier > 0 and n_layers > 1:
        total = redistribute_layer_water(total, soil_column, params.redistribution_multiplier)

    plant = np.minimum(total, capacity)
    if params.evaporation_depth > 0:
        dry = np.nan_to_num(compute_dry_capacity(soil_column.theta_wp, soil_column.bounds, params.evaporation_depth))
        with np.errstate(divide="ignore", invalid="ignore"):
            fullness = np.where(capacity + dry > 0, np.maximum(plant + dry, 0.0) / (capacity + dry), 0.0)
        available = total + dry
    else:
        with np.errstate(divide="ignore", invalid="ignore"):
            fullness = np.where(capacity > 0, plant / capacity, 0.0)
        available = total
    demand = pet if params.aspect_strength == 0 else pet * terrain_derivatives.solar_ratio**params.aspect_strength
    roots = compute_root_fractions(soil_column.bounds, params.root_scale)
    evaporation = np.empty_like(total)
    for layer in range(n_layers):
        layer_demand = demand if n_layers == 1 else demand * roots[layer]
        evaporation[layer] = np.minimum(layer_demand * fullness[layer] ** params.stress_exponent, np.maximum(available[layer], 0.0) if params.evaporation_depth > 0 else available[layer])

    fluxes = np.empty((len(SubsurfaceBucketFlux), *surface_shape), dtype=np.float64)
    fluxes[SubsurfaceBucketFlux.INFILTRATION] = infiltration
    fluxes[SubsurfaceBucketFlux.INFLOW] = inflow
    fluxes[SubsurfaceBucketFlux.SURFACE_FLOW] = surface_flow.reshape(surface_shape)
    fluxes[SubsurfaceBucketFlux.SUBSURFACE_LATERAL_FLOW] = column_lateral
    fluxes[SubsurfaceBucketFlux.PERCOLATION] = percolation
    fluxes[SubsurfaceBucketFlux.RUNOFF] = runoff.reshape(surface_shape)
    fluxes[SubsurfaceBucketFlux.EVAPORATION] = evaporation.sum(axis=0) if n_layers > 1 else evaporation[0]
    return total - evaporation, fluxes


F = SubsurfaceBucketFlux


def _derivatives(elevation, cell_size=10.0) -> TerrainDerivatives:
    from terrasim2.k.terrain_grid import TerrainGrid

    return TerrainDerivatives(TerrainGrid(elevation=np.asarray(elevation, dtype=float), cell_size=cell_size))


def _column(shape=(1, 1), k_sat=7.2e-4) -> SoilColumn:
    """Two layers of one sandy-loam-like soil: 0.1 m over 0.2 m, plant stores 15 and 30 mm, free stores 20 and 40 mm."""
    full = lambda top, bottom: np.stack([np.full(shape, top, dtype=float), np.full(shape, bottom, dtype=float)])  # noqa: E731
    return SoilColumn([0.0, 0.1, 0.3], full(15.0, 30.0), full(k_sat, k_sat), full(3.0, 3.0), full(0.45, 0.45), full(0.25, 0.25), full(0.10, 0.10), full(-1.7, -1.7))


def t1():
    """One layer is the subsurface step exactly: a year at a real site, bit for bit, state and fluxes."""
    from pathlib import Path

    from terrasim2.f.get_values_on_cells import get_values_on_cells
    from terrasim2.f.load_model_inputs import load_model_inputs
    from terrasim2.f.step_subsurface_bucket_model import step_subsurface_bucket_model
    from terrasim2.k.subsurface_bucket_params import SubsurfaceBucketParams

    inputs = load_model_inputs(Path(__file__).resolve().parents[2] / "data" / "dev_sites" / "tarrawarra" / "model_inputs")
    hydraulics = inputs.soil.compute_hydraulics(inputs.root_depth)
    hydraulics.capacity = inputs.grid.capacity
    column = SoilColumn.from_hydraulics(hydraulics)
    derivatives = TerrainDerivatives(inputs.grid, inputs.latitude)
    settings = dict(stress_exponent=1.5, percolation_fraction=0.01, rain_hours=6.0, lateral_multiplier=3.0, aspect_strength=2.0)
    single = 0.6 * (hydraulics.capacity + hydraulics.free_capacity)
    layered = single[None].copy()
    for day in range(120):
        rain, pet = get_values_on_cells(inputs.cell_map, inputs.rain, day), get_values_on_cells(inputs.cell_map, inputs.pet, day)
        single, expected = step_subsurface_bucket_model(single, hydraulics, rain, pet, derivatives, SubsurfaceBucketParams(**settings))
        layered, fluxes = step_layered_bucket_model(layered, column, rain, pet, derivatives, LayeredBucketParams(**settings))
        assert np.array_equal(layered[0], single, equal_nan=True), f"state differs on day {day}"
        assert np.array_equal(fluxes, expected, equal_nan=True), f"fluxes differ on day {day}"
    assert np.nanmax(fluxes[F.EVAPORATION]) > 0 and np.isfinite(single).any()


def t2():
    """Rain fills from the top: 10 mm onto a column at field capacity enters the top layer's free store, and a
    day's gravity drainage at the layer's conductivity moves down, all of it in a conductive soil and the
    hand-computed part in a tight one; nothing leaves the flat, sealed column; rain beyond the room runs off."""
    d = _derivatives([[0.0]])
    dry = np.zeros((1, 1))
    column = _column()
    start = column.capacity.copy()
    new, f = step_layered_bucket_model(start, column, np.full((1, 1), 10.0), dry, d, LayeredBucketParams())
    assert f[F.INFILTRATION][0, 0] == 10.0 and f[F.PERCOLATION][0, 0] == 0.0 and f[F.SUBSURFACE_LATERAL_FLOW][0, 0] == 0.0
    assert np.allclose(new[:, 0, 0], [15.0, 40.0]), "at this conductivity a day drains the whole 10 mm down"
    tight = _column(k_sat=7.2e-6)
    slow, f = step_layered_bucket_model(start, tight, np.full((1, 1), 5.0), dry, d, LayeredBucketParams())
    expected_down = 7.2e-6 * (0.30 / 0.45) ** 9 * 9.81 * 86400
    assert abs(expected_down - 0.159) < 0.001
    assert np.allclose(slow[:, 0, 0], [20.0 - expected_down, 30.0 + expected_down]) and abs(slow.sum() - start.sum() - 5.0) < 1e-9
    soak, f = step_layered_bucket_model(start, column, np.full((1, 1), 50.0), dry, d, LayeredBucketParams())
    assert f[F.INFILTRATION][0, 0] == 50.0 and np.allclose(soak[:, 0, 0], [25.0, 70.0]), "20 mm fills the top, 30 goes on down, then 10 more drains into the room left"
    flood, f = step_layered_bucket_model(start, column, np.full((1, 1), 100.0), dry, d, LayeredBucketParams())
    assert f[F.INFILTRATION][0, 0] == 60.0 and f[F.RUNOFF][0, 0] == 40.0, "the column's 60 mm of room fills and the rest runs off"
    assert np.allclose(flood[:, 0, 0], [35.0, 70.0])
    limited, f = step_layered_bucket_model(start, tight, np.full((1, 1), 10.0), dry, d, LayeredBucketParams(rain_hours=1.0))
    assert np.isclose(f[F.INFILTRATION][0, 0], 7.2e-6 * 9.81 * 3600.0) and np.isclose(f[F.RUNOFF][0, 0], 10.0 - 7.2e-6 * 9.81 * 3600.0), "an hour of rain enters at the top layer's saturated rate"


def t3():
    """Drainage cannot overfill the layer below, and with a free-draining base the bottom layer's free water percolates out."""
    column = _column()
    d = _derivatives([[0.0]])
    dry = np.zeros((1, 1))
    full_below = np.array([[[35.0]], [[70.0]]])
    held, f = step_layered_bucket_model(full_below, column, dry, dry, d, LayeredBucketParams())
    assert np.array_equal(held, full_below), "a saturated layer below takes nothing, and the sealed base lets nothing out"
    drained, f = step_layered_bucket_model(full_below, column, dry, dry, d, LayeredBucketParams(percolation_fraction=1.0))
    saturated_day = 7.2e-4 * 9.81 * 86400
    assert saturated_day > 40.0, "a day at saturated conductivity is more than the bottom free store"
    assert np.isclose(f[F.PERCOLATION][0, 0], 40.0), "the bottom layer's whole free store percolates"
    assert np.allclose(drained[:, 0, 0], [15.0, 30.0 + 20.0]), "the top's free water follows into the room that opens below"
    assert abs(full_below.sum() - drained.sum() - f[F.PERCOLATION][0, 0]) < 1e-9


def t4():
    """Evaporation is shared by the roots: evenly spread roots take demand by thickness, shallow roots take the
    top layer first, and a dry layer's share is not made up by the others."""
    column = _column()
    d = _derivatives([[0.0]])
    dry = np.zeros((1, 1))
    pet = np.full((1, 1), 6.0)
    at_capacity = column.capacity.copy()
    even, f = step_layered_bucket_model(at_capacity, column, dry, pet, d, LayeredBucketParams())
    assert np.allclose(at_capacity[:, 0, 0] - even[:, 0, 0], [2.0, 4.0]) and np.isclose(f[F.EVAPORATION][0, 0], 6.0)
    shallow, f = step_layered_bucket_model(at_capacity, column, dry, pet, d, LayeredBucketParams(root_scale=0.1))
    taken = at_capacity[:, 0, 0] - shallow[:, 0, 0]
    assert taken[0] > taken[1] and np.isclose(taken.sum(), 6.0) and np.allclose(taken, 6.0 * compute_root_fractions(column.bounds, 0.1))
    top_dry = np.array([[[0.0]], [[30.0]]])
    stressed, f = step_layered_bucket_model(top_dry, column, dry, pet, d, LayeredBucketParams())
    assert np.isclose(f[F.EVAPORATION][0, 0], 4.0) and np.allclose(stressed[:, 0, 0], [0.0, 26.0])
    half = 0.5 * column.capacity
    squared, f = step_layered_bucket_model(half, column, dry, pet, d, LayeredBucketParams(stress_exponent=2.0))
    assert np.isclose(f[F.EVAPORATION][0, 0], 6.0 * 0.25)


def t5():
    """On a slope each layer drains by its own thickness, the column's lateral flow reaches the cell below and is
    shared by the room its layers have; water is conserved over the grid; a wrong state shape is refused."""
    column = _column((1, 3))
    d = _derivatives([[2.0, 1.0, 0.0]])
    dry = np.zeros((1, 3))
    start = np.stack([np.array([[35.0, 15.0, 35.0]]), np.array([[70.0, 30.0, 70.0]])])
    new, f = step_layered_bucket_model(start, column, dry, dry, d, LayeredBucketParams())
    per_metre = 7.2e-4 * 9.81 * 0.1 / 10.0 * 86400
    assert np.allclose(f[F.SUBSURFACE_LATERAL_FLOW], [[per_metre * 0.3, 0.0, 0.0]]), "saturated layers pass thickness times the Darcy rate; the outlet has no slope to drain down"
    assert np.allclose(f[F.INFLOW], [[0.0, per_metre * 0.3, 0.0]])
    assert np.allclose(new[:, 0, 1] - start[:, 0, 1], per_metre * 0.3 * np.array([20.0, 40.0]) / 60.0), "shared by room, 20 and 40 mm"
    assert np.allclose(new[:, 0, 0], [35.0 - per_metre * 0.3, 70.0]), "the top layer refills what the bottom one lost downslope"
    assert abs(new.sum() - start.sum() + f[F.RUNOFF].sum() + f[F.PERCOLATION].sum()) < 1e-9
    try:
        step_layered_bucket_model(start[0], column, dry, dry, d, LayeredBucketParams())
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a state without layers")


def t6():
    """With an evaporation depth the top layer dries past wilting point, slower as its dry store empties and never
    below it; rain refills the dry store first; without the depth nothing changes; water is conserved."""
    column = _column()
    d = _derivatives([[0.0]])
    dry = np.zeros((1, 1))
    pet = np.full((1, 1), 6.0)
    params = LayeredBucketParams(evaporation_depth=0.1)
    at_wilting = np.array([[[0.0]], [[30.0]]])
    dried, f = step_layered_bucket_model(at_wilting, column, dry, pet, d, params)
    assert np.allclose(dried[:, 0, 0], [-0.5, 26.0]), "dry store 5 mm under a 15 mm plant store: fullness 0.25 of the top's 2 mm share"
    assert np.isclose(f[F.EVAPORATION][0, 0], 4.5) and abs(at_wilting.sum() - dried.sum() - 4.5) < 1e-12
    air_dry = np.array([[[-5.0]], [[30.0]]])
    stopped, f = step_layered_bucket_model(air_dry, column, dry, pet, d, params)
    assert np.allclose(stopped[:, 0, 0], [-5.0, 26.0]), "an air-dry layer gives nothing more"
    wetted, f = step_layered_bucket_model(air_dry, column, np.full((1, 1), 3.0), dry, d, params)
    assert np.allclose(wetted[:, 0, 0], [-2.0, 30.0]) and np.isclose(f[F.INFILTRATION][0, 0], 3.0)
    state = column.capacity.copy()
    for _ in range(400):
        state, f = step_layered_bucket_model(state, column, dry, pet, d, params)
    assert -5.0 <= state[0, 0, 0] < -4.0 and state[1, 0, 0] >= 0.0, "a long dry spell takes the top towards air-dry and the bottom to wilting point"
    off, _ = step_layered_bucket_model(at_wilting, column, dry, pet, d, LayeredBucketParams())
    assert np.allclose(off[:, 0, 0], [0.0, 26.0])


def t7():
    """With a redistribution multiplier water moves between layers below field capacity: up into a dry top from a
    wet bottom, down from a wet top into a dry bottom, by redistribute_layer_water's amount after the day's
    drainage; no flux records it and the column's total holds; evaporation then reads the moved state; without
    the multiplier nothing moves; one layer is unchanged by it."""
    column = _column()
    d = _derivatives([[0.0]])
    dry = np.zeros((1, 1))
    on = LayeredBucketParams(redistribution_multiplier=1.0)
    wet_below = np.array([[[1.0]], [[30.0]]])
    risen, f = step_layered_bucket_model(wet_below, column, dry, dry, d, on)
    assert risen[0, 0, 0] > 1.0 and abs(risen.sum() - wet_below.sum()) < 1e-12 and not f.any()
    assert np.array_equal(risen, redistribute_layer_water(wet_below, column, 1.0))
    still, _ = step_layered_bucket_model(wet_below, column, dry, dry, d, LayeredBucketParams())
    assert np.array_equal(still, wet_below)
    wet_above = np.array([[[15.0]], [[2.0]]])
    sunk, f = step_layered_bucket_model(wet_above, column, dry, dry, d, on)
    assert sunk[1, 0, 0] > 2.0 and abs(sunk.sum() - wet_above.sum()) < 1e-12
    pet = np.full((1, 1), 6.0)
    dried, f = step_layered_bucket_model(wet_below, column, dry, pet, d, on)
    assert np.isclose(f[F.EVAPORATION][0, 0], 2.0 * risen[0, 0, 0] / 15.0 + 4.0 * risen[1, 0, 0] / 30.0)
    assert abs(wet_below.sum() - dried.sum() - f[F.EVAPORATION][0, 0]) < 1e-12
    rained, f = step_layered_bucket_model(column.capacity.copy(), column, np.full((1, 1), 10.0), dry, d, on)
    assert np.isclose(rained.sum(), column.capacity.sum() + 10.0) and (rained <= column.total_capacity).all()
    single = SoilColumn([0.0, 0.3], np.full((1, 1, 1), 45.0), np.full((1, 1, 1), 7.2e-4), np.full((1, 1, 1), 3.0), np.full((1, 1, 1), 0.45), np.full((1, 1, 1), 0.25), np.full((1, 1, 1), 0.10))
    state = np.full((1, 1, 1), 50.0)
    a, fa = step_layered_bucket_model(state, single, dry, pet, d, on)
    b, fb = step_layered_bucket_model(state, single, dry, pet, d, LayeredBucketParams())
    assert np.array_equal(a, b) and np.array_equal(fa, fb)


def t():
    t1()
    t2()
    t3()
    t4()
    t5()
    t6()
    t7()
