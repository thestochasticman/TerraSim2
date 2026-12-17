import numpy as np

from terrasim2.k.soil_column import SoilColumn


def compute_layer_water_content(moisture: np.ndarray, soil_column: SoilColumn) -> np.ndarray:
    """The volumetric water content of each soil layer, from the water the layered step holds in it.

    The layered step holds each layer's water as millimetres above its
    wilting point, so the content a probe in that layer would read is::

        theta = theta_wp + moisture / (thickness * 1000)

    Parameters
    ----------
    moisture : ndarray, millimetres (mm)
        Stored water per layer and cell, shape (L, rows, cols) or
        (T, L, rows, cols).
    soil_column : SoilColumn
        L layers on (rows, cols).

    Returns
    -------
    ndarray, m3 m-3
        The same shape as ``moisture``. NaN where the soil is unknown.
    """
    moisture = np.asarray(moisture, dtype=np.float64)
    expected = (soil_column.n_layers, *soil_column.shape)
    if moisture.shape[-3:] != expected:
        raise ValueError(f"moisture must end in the column's shape {expected}, got {moisture.shape}")
    return soil_column.theta_wp + moisture / (soil_column.thickness[:, None, None] * 1000.0)


def t():
    """Empty layers read wilting point, plant stores full read field capacity, saturated layers read saturation;
    a history keeps its time axis; a wrong shape is refused."""
    from terrasim2.k.soil_column import _example

    column = _example()
    assert np.allclose(compute_layer_water_content(np.zeros((2, 1, 2)), column)[:, 0, 0], [0.10, 0.20])
    assert np.allclose(compute_layer_water_content(column.capacity, column)[:, 0, 0], [0.25, 0.30])
    assert np.allclose(compute_layer_water_content(column.total_capacity, column)[:, 0, 1], [0.45, 0.40])
    history = np.stack([np.zeros((2, 1, 2)), column.capacity])
    assert compute_layer_water_content(history, column).shape == (2, 2, 1, 2)
    try:
        compute_layer_water_content(np.zeros((1, 2)), column)
    except ValueError as err:
        assert "shape" in str(err)
    else:
        raise AssertionError("expected ValueError for a state without layers")
