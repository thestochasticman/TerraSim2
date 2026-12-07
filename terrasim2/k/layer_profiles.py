import numpy as np
import numpy.typing as npt

from terrasim2.f.compute_campbell_water_potential import compute_campbell_water_potential
from terrasim2.k.campbell_params import CampbellParams


class LayerProfiles:
    """Daily water content per soil layer at chosen cells, with each layer's retention curve: what a plant model reads.

    A plant model with a layered soil takes the volumetric content of
    each layer and turns it into a water potential with a retention
    curve. This carries both, so the potential the plant model computes
    is the one TerraSim2's soil implies. Made by
    ``compute_layer_profiles``; kept on disk by ``write_layer_profiles``.

    Parameters
    ----------
    dates : array_like of datetime64[D], dimensionless
        Shape (T,), consecutive days.
    bounds : array_like, m
        Shape (L + 1,), ascending from 0: layer i spans ``bounds[i]`` to
        ``bounds[i + 1]`` below the surface.
    row, col : array_like of int, dimensionless
        Shape (K,): the cells, on the site's grid.
    theta : array_like, m3 m-3
        Shape (T, L, K): volumetric water content at the end of each day.
    theta_s : array_like, m3 m-3
        Shape (L, K): saturated content, Campbell's.
    psi_e : array_like, J kg-1
        Shape (L, K): air-entry potential, negative.
    b : array_like, dimensionless
        Shape (L, K): Campbell's exponent.
    meta : dict, optional
        Free-form provenance, JSON values only.

    Attributes
    ----------
    dates, bounds, row, col, theta, theta_s, psi_e, b, meta : as given, as arrays
    n_days, n_layers, n_cells : int, dimensionless
    thickness : ndarray (L,), m
    """

    FORMAT_VERSION = 1
    MEGAPASCALS_PER_JOULE_PER_KILOGRAM = 1e-3
    """For water at 1000 kg m-3, 1 J kg-1 is 1 kPa."""

    def __init__(self, dates: npt.ArrayLike, bounds: npt.ArrayLike, row: npt.ArrayLike, col: npt.ArrayLike, theta: npt.ArrayLike, theta_s: npt.ArrayLike, psi_e: npt.ArrayLike, b: npt.ArrayLike, meta: dict | None = None):
        self.dates = np.asarray(dates, dtype="datetime64[D]")
        self.bounds = np.asarray(bounds, dtype=np.float64)
        self.row = np.asarray(row, dtype=np.int64)
        self.col = np.asarray(col, dtype=np.int64)
        self.theta = np.asarray(theta, dtype=np.float64)
        self.theta_s = np.asarray(theta_s, dtype=np.float64)
        self.psi_e = np.asarray(psi_e, dtype=np.float64)
        self.b = np.asarray(b, dtype=np.float64)
        self.meta = dict(meta or {})
        if self.dates.ndim != 1 or self.dates.size == 0 or np.any(np.diff(self.dates).astype(int) != 1):
            raise ValueError("dates must be one or more consecutive days")
        if self.bounds.ndim != 1 or self.bounds.size < 2 or self.bounds[0] != 0 or np.any(np.diff(self.bounds) <= 0):
            raise ValueError("bounds must be one ascending vector starting at 0")
        if self.row.ndim != 1 or self.row.shape != self.col.shape:
            raise ValueError("row and col must be 1-D and the same length")
        expected = (self.dates.size, self.bounds.size - 1, self.row.size)
        if self.theta.shape != expected:
            raise ValueError(f"theta must have shape {expected}, got {self.theta.shape}")
        for name in ("theta_s", "psi_e", "b"):
            if getattr(self, name).shape != expected[1:]:
                raise ValueError(f"{name} must have shape {expected[1:]}, got {getattr(self, name).shape}")

    @property
    def n_days(self) -> int:
        return self.dates.size

    @property
    def n_layers(self) -> int:
        return self.bounds.size - 1

    @property
    def n_cells(self) -> int:
        return self.row.size

    @property
    def thickness(self) -> np.ndarray:
        return np.diff(self.bounds)

    def compute_water_potential(self) -> np.ndarray:
        """The matric potential of each layer on each day, by its own Campbell curve.

        Returns
        -------
        ndarray (T, L, K), J kg-1
            Negative; multiply by ``MEGAPASCALS_PER_JOULE_PER_KILOGRAM``
            for MPa. NaN where the soil is unknown.
        """
        potential = np.full(self.theta.shape, np.nan)
        known = np.isfinite(self.theta_s) & np.isfinite(self.psi_e) & np.isfinite(self.b)
        if np.any(known):
            params = CampbellParams(self.theta_s[known], self.psi_e[known], self.b[known])
            potential[:, known] = compute_campbell_water_potential(self.theta[:, known], params)
        return potential


def _example() -> "LayerProfiles":
    """Two days, two layers (0-0.1, 0.1-0.3 m), two cells; the second cell's deep layer has no known soil."""
    theta = [[[0.40, 0.20], [0.20, 0.30]], [[0.20, 0.10], [0.10, 0.30]]]
    nan = np.nan
    return LayerProfiles(["2024-01-01", "2024-01-02"], [0.0, 0.1, 0.3], [3, 5], [4, 6], theta, [[0.40, 0.40], [0.40, nan]], [[-2.0, -2.0], [-2.0, nan]], [[3.0, 3.0], [3.0, nan]], {"site": "example"})


def t1():
    """Holds its arrays and counts; potentials follow each layer's curve; unknown soil gives NaN."""
    profiles = _example()
    assert (profiles.n_days, profiles.n_layers, profiles.n_cells) == (2, 2, 2) and np.allclose(profiles.thickness, [0.1, 0.2])
    potential = profiles.compute_water_potential()
    assert np.allclose(potential[:, 0], [[-2.0, -16.0], [-16.0, -128.0]]) and np.allclose(potential[:, 1, 0], [-16.0, -128.0])
    assert np.isnan(potential[:, 1, 1]).all()
    assert np.isclose(-1500.0 * LayerProfiles.MEGAPASCALS_PER_JOULE_PER_KILOGRAM, -1.5), "the book's wilting point is -1.5 MPa"
    assert profiles.meta == {"site": "example"}


def t2():
    """Refuses gaps in the dates, bounds not starting at the surface, and arrays of other shapes."""
    good = dict(dates=["2024-01-01", "2024-01-02"], bounds=[0.0, 0.1, 0.3], row=[3, 5], col=[4, 6], theta=np.zeros((2, 2, 2)), theta_s=np.ones((2, 2)), psi_e=-np.ones((2, 2)), b=np.ones((2, 2)))
    LayerProfiles(**good)
    for bad in ({"dates": ["2024-01-01", "2024-01-03"]}, {"bounds": [0.1, 0.2, 0.3]}, {"col": [4]}, {"theta": np.zeros((2, 3, 2))}, {"psi_e": -np.ones((2, 3))}):
        try:
            LayerProfiles(**{**good, **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {list(bad)}")


def t():
    t1()
    t2()
