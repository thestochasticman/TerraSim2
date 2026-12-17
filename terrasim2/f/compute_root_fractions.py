import math

import numpy as np
import numpy.typing as npt


def compute_root_fractions(bounds: npt.ArrayLike, root_scale: float = math.inf) -> np.ndarray:
    """The share of the roots in each soil layer, for a root density that falls off exponentially with depth.

    The density at depth z is proportional to ``exp(-z / root_scale)``,
    cut off at the last bound, so layer i holds::

        (exp(-top_i / root_scale) - exp(-bottom_i / root_scale)) / (1 - exp(-depth / root_scale))

    With an infinite scale the density is even and a layer's share is
    its share of the depth.

    Parameters
    ----------
    bounds : array_like, m
        Shape (L + 1,), ascending from 0 to the root depth.
    root_scale : float, m
        The depth over which root density falls by a factor e. Positive;
        infinity for an even spread.

    Returns
    -------
    ndarray (L,), dimensionless
        Positive, summing to 1.
    """
    bounds = np.asarray(bounds, dtype=np.float64)
    if bounds.ndim != 1 or bounds.size < 2 or bounds[0] != 0 or np.any(np.diff(bounds) <= 0):
        raise ValueError("bounds must be one ascending vector starting at 0")
    if not root_scale > 0:
        raise ValueError(f"root_scale must be positive, got {root_scale}")
    if math.isinf(root_scale):
        return np.diff(bounds) / bounds[-1]
    remaining = np.exp(-bounds / root_scale)
    return -np.diff(remaining) / (1.0 - remaining[-1])


def t():
    """An even spread follows thickness; a 0.1 m scale puts 1 - 1/e of an unbounded profile's roots in the top 0.1 m,
    rescaled to the root depth; one layer holds everything; bad bounds and scales are refused."""
    assert np.allclose(compute_root_fractions([0.0, 0.1, 0.3]), [1.0 / 3.0, 2.0 / 3.0])
    assert compute_root_fractions([0.0, 0.3]).tolist() == [1.0] and compute_root_fractions([0.0, 0.3], 0.1).tolist() == [1.0]
    shares = compute_root_fractions([0.0, 0.1, 0.3], 0.1)
    within = 1.0 - math.exp(-3.0)
    assert np.allclose(shares, [(1.0 - math.exp(-1.0)) / within, (math.exp(-1.0) - math.exp(-3.0)) / within]) and abs(shares.sum() - 1.0) < 1e-12
    assert shares[0] > 0.6, "most roots sit in the top layer"
    assert np.allclose(compute_root_fractions([0.0, 0.1, 0.3], 1e9), [1.0 / 3.0, 2.0 / 3.0], atol=1e-6), "a very long scale tends to the even spread"
    for bad in (dict(bounds=[0.1, 0.3]), dict(bounds=[0.0]), dict(bounds=[0.0, 0.3], root_scale=0.0)):
        try:
            compute_root_fractions(**bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
