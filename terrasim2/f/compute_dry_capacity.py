import numpy as np

from terrasim2.f.compute_layer_thickness_in_depth import compute_layer_thickness_in_depth

# The content the surface soil dries to in air, as a share of its wilting point (FAO-56, eq. 73).
AIR_DRY_FRACTION = 0.5


def compute_dry_capacity(theta_wp: np.ndarray, layer_bounds: np.ndarray, evaporation_depth: float) -> np.ndarray:
    """The water each layer holds between air-dry and wilting point within the depth evaporation dries.

    Roots stop at the wilting point, but the soil near the surface goes
    on drying by evaporation, to about half its wilting point (FAO-56's
    total evaporable water, eq. 73). A layer holds, below its wilting
    point::

        dry_capacity = (1 - AIR_DRY_FRACTION) * theta_wp * (the layer's thickness above evaporation_depth) * 1000

    Parameters
    ----------
    theta_wp : ndarray (L, rows, cols), m3 m-3
        Content at wilting point per layer.
    layer_bounds : ndarray (L + 1,), m
        Depths of the layer edges, the surface first.
    evaporation_depth : float, m
        How deep evaporation dries the soil below wilting point. 0 for none.

    Returns
    -------
    ndarray (L, rows, cols), millimetres (mm)
        Zero in layers wholly below the depth.
    """
    if evaporation_depth < 0:
        raise ValueError(f"evaporation_depth must be non-negative, got {evaporation_depth}")
    within = compute_layer_thickness_in_depth(np.asarray(layer_bounds, dtype=float), float(evaporation_depth))
    return (1.0 - AIR_DRY_FRACTION) * np.asarray(theta_wp, dtype=float) * within[:, None, None] * 1000.0


def t1():
    """A 0.1 m depth takes the whole first layer and half of the second; nothing below; hand-computed."""
    theta_wp = np.full((3, 1, 2), 0.2)
    dry = compute_dry_capacity(theta_wp, np.array([0.0, 0.05, 0.15, 0.3]), 0.1)
    assert dry.shape == (3, 1, 2) and np.allclose(dry[:, 0, 0], [5.0, 5.0, 0.0])


def t2():
    """No depth, no dry store; a negative depth is refused."""
    assert not compute_dry_capacity(np.full((2, 1, 1), 0.2), np.array([0.0, 0.1, 0.3]), 0.0).any()
    try:
        compute_dry_capacity(np.full((2, 1, 1), 0.2), np.array([0.0, 0.1, 0.3]), -0.1)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for a negative depth")


def t():
    t1()
    t2()
