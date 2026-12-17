import numpy as np
import numpy.typing as npt


def compute_interval_water_content(layer_content: np.ndarray, bounds: npt.ArrayLike, depth_top: float, depth_bottom: float, axis: int = 0) -> np.ndarray:
    """The water content over a depth interval, from the contents of the soil layers it crosses.

    What a probe sensing ``depth_top`` to ``depth_bottom`` would read in
    a layered soil: the mean of the layers' contents weighted by how
    much of the interval lies in each. The part of the interval below
    the last layer is left out of the mean, so an interval reaching past
    the layers reads the part that is modelled.

    Parameters
    ----------
    layer_content : ndarray, m3 m-3
        Content per layer, the layers along ``axis``, L of them.
    bounds : array_like, m
        Shape (L + 1,), ascending from 0: layer i spans ``bounds[i]`` to
        ``bounds[i + 1]``.
    depth_top, depth_bottom : float, m
        The interval, ``0 <= depth_top < depth_bottom``.
    axis : int, dimensionless
        Which axis of ``layer_content`` runs over the layers.

    Returns
    -------
    ndarray, m3 m-3
        ``layer_content`` without its layer axis. All NaN when the
        interval lies wholly below the layers.
    """
    bounds = np.asarray(bounds, dtype=np.float64)
    content = np.asarray(layer_content, dtype=np.float64)
    if bounds.ndim != 1 or bounds.size < 2 or bounds[0] != 0 or np.any(np.diff(bounds) <= 0):
        raise ValueError("bounds must be one ascending vector starting at 0")
    if content.shape[axis] != bounds.size - 1:
        raise ValueError(f"layer_content must have {bounds.size - 1} layers along axis {axis}, got {content.shape}")
    if not 0 <= depth_top < depth_bottom:
        raise ValueError(f"the interval must satisfy 0 <= depth_top < depth_bottom, got {depth_top} to {depth_bottom}")
    overlap = np.clip(np.minimum(bounds[1:], depth_bottom) - np.maximum(bounds[:-1], depth_top), 0.0, None)
    moved = np.moveaxis(content, axis, 0)
    if overlap.sum() == 0:
        return np.full(moved.shape[1:], np.nan)
    crossed = np.flatnonzero(overlap > 0)
    weights = overlap[crossed] / overlap.sum()
    return np.tensordot(weights, moved[crossed], axes=(0, 0))


def t():
    """Hand-computed on layers 0–0.1, 0.1–0.3 and 0.3–0.6 m holding 0.10, 0.20 and 0.40: an interval inside one layer
    reads it, one across two is weighted by overlap, one past the bottom reads the modelled part, one below is NaN."""
    bounds = [0.0, 0.1, 0.3, 0.6]
    content = np.array([[0.10, 0.12], [0.20, 0.22], [0.40, 0.42]])
    assert np.allclose(compute_interval_water_content(content, bounds, 0.15, 0.25), [0.20, 0.22])
    assert np.allclose(compute_interval_water_content(content, bounds, 0.0, 0.3), [(0.10 + 2 * 0.20) / 3, (0.12 + 2 * 0.22) / 3])
    assert np.allclose(compute_interval_water_content(content, bounds, 0.25, 0.35), [0.30, 0.32]), "half in each of the lower two"
    assert np.allclose(compute_interval_water_content(content, bounds, 0.5, 0.9), [0.40, 0.42]), "only 0.5 to 0.6 m is modelled"
    assert np.isnan(compute_interval_water_content(content, bounds, 0.6, 0.9)).all()
    history = np.stack([content, content + 0.01])
    over_time = compute_interval_water_content(history, bounds, 0.0, 0.1, axis=1)
    assert over_time.shape == (2, 2) and np.allclose(over_time, [[0.10, 0.12], [0.11, 0.13]])
    unknown = content.copy()
    unknown[2, 0] = np.nan
    assert np.allclose(compute_interval_water_content(unknown, bounds, 0.0, 0.3), [(0.10 + 2 * 0.20) / 3, (0.12 + 2 * 0.22) / 3]), "an unknown layer the interval does not cross is ignored"
    assert np.isnan(compute_interval_water_content(unknown, bounds, 0.25, 0.35)[0])
    for bad in (dict(bounds=[0.1, 0.3, 0.6, 0.9]), dict(depth_top=0.3, depth_bottom=0.3), dict(axis=1)):
        try:
            compute_interval_water_content(**{**dict(layer_content=content, bounds=bounds, depth_top=0.0, depth_bottom=0.3), **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
