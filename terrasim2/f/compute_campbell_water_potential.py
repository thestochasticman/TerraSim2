import numpy as np

from terrasim2.k.campbell_params import CampbellParams


def compute_campbell_water_potential(theta: np.ndarray | float, params: CampbellParams) -> np.ndarray:
    """Matric potential at a volumetric water content, by Campbell's curve.

    The inverse of ``compute_campbell_water_content`` (eq. 5.27 of
    Bittelli, Campbell and Tomei, 2015) below saturation::

        psi = psi_e * (theta / theta_s) ** (-b)

    At and above the saturated content the curve gives no single
    potential; the air-entry potential is returned.

    Parameters
    ----------
    theta : ndarray or float, m3 m-3
        Volumetric water content, positive. Any shape that broadcasts
        against the parameters.
    params : CampbellParams
        The soil's curve.

    Returns
    -------
    ndarray, J kg-1
        Matric potential, negative; ``psi_e`` at saturation and falling
        without bound as the content goes to zero. NaN where ``theta`` is.
    """
    theta = np.asarray(theta, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.minimum(theta / params.theta_s, 1.0)
        return params.psi_e * ratio ** (-params.b)


def t1():
    """Hand values: saturation gives air entry, half saturation with b = 3 gives eight times it."""
    p = CampbellParams(theta_s=0.4, psi_e=-2.0, b=3.0)
    assert np.allclose(compute_campbell_water_potential(np.array([0.4, 0.5, 0.2, 0.1]), p), [-2.0, -2.0, -16.0, -128.0])
    assert compute_campbell_water_potential(0.2, p).shape == ()
    assert np.isnan(compute_campbell_water_potential(np.nan, p))


def t2():
    """Inverts compute_campbell_water_content below air entry, with one curve per cell."""
    from terrasim2.f.compute_campbell_water_content import compute_campbell_water_content

    p = CampbellParams(theta_s=np.array([0.40, 0.50]), psi_e=np.array([-1.5, -4.0]), b=np.array([2.5, 8.0]))
    psi = np.array([[-10.0, -10.0], [-500.0, -500.0], [-1500.0, -33.0]])
    assert np.allclose(compute_campbell_water_potential(compute_campbell_water_content(psi, p), p), psi)


def t():
    t1()
    t2()
