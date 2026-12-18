import numpy as np
import numpy.typing as npt

from terrasim2.k.soil_hydraulics import SoilHydraulics


class SoilColumn:
    """Each cell's soil as a stack of layers down to the root depth, for a step that keeps water per layer.

    Where ``SoilHydraulics`` treats the root zone as one soil, this keeps
    every layer the roots reach with its own thickness, capacity and
    retention curve. Layer 0 is at the surface. The layers are the soil
    source's, cut off at the root depth, so the last one may be thinner
    than the source's. Built by ``SoilLayers.compute_column``.

    Parameters
    ----------
    bounds : array_like, m
        Shape (L + 1,), ascending from 0 to the root depth: layer i spans
        ``bounds[i]`` to ``bounds[i + 1]``.
    capacity : array_like, millimetres (mm)
        Shape (L, rows, cols): the plant store of each layer, between
        wilting point and field capacity. NaN where the soil is unknown.
    k_sat : array_like, kg s m-3
        Shape (L, rows, cols): saturated conductivity.
    b : array_like, dimensionless
        Shape (L, rows, cols): Campbell's exponent.
    theta_s, theta_fc, theta_wp : array_like, m3 m-3
        Shape (L, rows, cols): the contents at saturation, field capacity
        and wilting point.
    psi_e : array_like or None, J kg-1
        Shape (L, rows, cols): Campbell's air-entry potential, negative.
        Optional; only what reads a layer's matric potential needs it
        (``redistribute_layer_water``).

    Attributes
    ----------
    bounds : ndarray (L + 1,), m
    thickness : ndarray (L,), m
    capacity, k_sat, b, theta_s, theta_fc, theta_wp : ndarray (L, rows, cols)
    psi_e : ndarray (L, rows, cols) or None, J kg-1
    n_layers : int, dimensionless
    shape : tuple[int, int], the terrain's ``(rows, cols)``
    root_depth : float, m, the last bound
    free_capacity : ndarray (L, rows, cols), mm
        Pore space between field capacity and saturation per layer.
    total_capacity : ndarray (L, rows, cols), mm
        ``capacity + free_capacity``: all a layer can hold above wilting point.
    """

    FIELDS = ("capacity", "k_sat", "b", "theta_s", "theta_fc", "theta_wp")

    def __init__(
        self,
        bounds: npt.ArrayLike,
        capacity: npt.ArrayLike,
        k_sat: npt.ArrayLike,
        b: npt.ArrayLike,
        theta_s: npt.ArrayLike,
        theta_fc: npt.ArrayLike,
        theta_wp: npt.ArrayLike,
        psi_e: npt.ArrayLike | None = None,
    ):
        self.bounds = np.asarray(bounds, dtype=np.float64)
        if self.bounds.ndim != 1 or self.bounds.size < 2 or self.bounds[0] != 0 or np.any(np.diff(self.bounds) <= 0):
            raise ValueError("bounds must be one ascending vector starting at 0")
        self.capacity = np.asarray(capacity, dtype=np.float64)
        if self.capacity.ndim != 3 or self.capacity.shape[0] != self.bounds.size - 1:
            raise ValueError(f"capacity must have shape ({self.bounds.size - 1}, rows, cols), got {self.capacity.shape}")
        for name, value in (("k_sat", k_sat), ("b", b), ("theta_s", theta_s), ("theta_fc", theta_fc), ("theta_wp", theta_wp)):
            arr = np.asarray(value, dtype=np.float64)
            if arr.shape != self.capacity.shape:
                raise ValueError(f"{name} must have the capacity's shape {self.capacity.shape}, got {arr.shape}")
            setattr(self, name, arr)
        self.psi_e = None if psi_e is None else np.asarray(psi_e, dtype=np.float64)
        if self.psi_e is not None and self.psi_e.shape != self.capacity.shape:
            raise ValueError(f"psi_e must have the capacity's shape {self.capacity.shape}, got {self.psi_e.shape}")

    @property
    def n_layers(self) -> int:
        return self.bounds.size - 1

    @property
    def shape(self) -> tuple[int, int]:
        return self.capacity.shape[1:]

    @property
    def root_depth(self) -> float:
        return float(self.bounds[-1])

    @property
    def thickness(self) -> np.ndarray:
        return np.diff(self.bounds)

    @property
    def free_capacity(self) -> np.ndarray:
        return (self.theta_s - self.theta_fc) * self.thickness[:, None, None] * 1000.0

    @property
    def total_capacity(self) -> np.ndarray:
        return self.capacity + self.free_capacity

    @classmethod
    def from_hydraulics(cls, soil_hydraulics: SoilHydraulics) -> "SoilColumn":
        """The one-layer column that is the same soil as a ``SoilHydraulics`` with one root depth."""
        soil_hydraulics.require_conductivity("SoilColumn.from_hydraulics")
        if isinstance(soil_hydraulics.root_depth, np.ndarray):
            raise ValueError("a column has one root depth; these hydraulics carry a field")
        h = soil_hydraulics
        return cls([0.0, h.root_depth], h.capacity[None], h.k_sat[None], h.b[None], h.theta_s[None], h.theta_fc[None], h.theta_wp[None])


def _example() -> SoilColumn:
    """Two layers on a (1, 2) grid: 0.1 m of a soil holding 0.15 available and 0.2 free, over 0.2 m of one holding 0.10 and 0.1."""
    full = lambda top, bottom: np.array([[[top, top]], [[bottom, bottom]]], dtype=float)  # noqa: E731
    return SoilColumn([0.0, 0.1, 0.3], full(15.0, 20.0), full(7e-4, 1e-4), full(3.0, 6.0), full(0.45, 0.40), full(0.25, 0.30), full(0.10, 0.20))


def t1():
    """Holds its layers; thickness, the free store and the total follow from the bounds and the contents."""
    column = _example()
    assert column.n_layers == 2 and column.shape == (1, 2) and column.root_depth == 0.3
    assert np.allclose(column.thickness, [0.1, 0.2])
    assert np.allclose(column.free_capacity[:, 0, 0], [(0.45 - 0.25) * 100.0, (0.40 - 0.30) * 200.0])
    assert np.allclose(column.total_capacity[:, 0, 1], [35.0, 40.0])


def t2():
    """One layer from a SoilHydraulics is the same soil; a root depth field, bad bounds and mismatched shapes are refused."""
    full = lambda v: np.full((2, 3), v, dtype=float)  # noqa: E731
    h = SoilHydraulics(full(45.0), 0.3, full(7e-4), full(3.0), full(0.45), full(0.25), full(0.10))
    column = SoilColumn.from_hydraulics(h)
    assert column.n_layers == 1 and column.shape == (2, 3) and column.root_depth == 0.3
    assert np.array_equal(column.capacity[0], h.capacity) and np.allclose(column.free_capacity[0], h.free_capacity)
    field = SoilHydraulics(full(45.0), full(0.3), full(7e-4), full(3.0), full(0.45), full(0.25), full(0.10))
    good = dict(bounds=[0.0, 0.1], capacity=np.ones((1, 2, 2)), k_sat=np.ones((1, 2, 2)), b=np.ones((1, 2, 2)), theta_s=np.ones((1, 2, 2)), theta_fc=np.ones((1, 2, 2)), theta_wp=np.ones((1, 2, 2)))
    for attempt in (
        lambda: SoilColumn.from_hydraulics(field),
        lambda: SoilColumn.from_hydraulics(SoilHydraulics(full(45.0), 0.3)),
        lambda: SoilColumn(**{**good, "bounds": [0.1, 0.2]}),
        lambda: SoilColumn(**{**good, "bounds": [0.0, 0.1, 0.3]}),
        lambda: SoilColumn(**{**good, "b": np.ones((1, 2, 3))}),
        lambda: SoilColumn(**good, psi_e=-np.ones((1, 2, 3))),
    ):
        try:
            attempt()
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")
    assert column.psi_e is None and np.array_equal(SoilColumn(**good, psi_e=-np.ones((1, 2, 2))).psi_e, -np.ones((1, 2, 2)))


def t():
    t1()
    t2()
