import numpy as np

from terrasim2.k.site_observations import SiteObservations
from terrasim2.k.soil_hydraulics import SoilHydraulics


def compute_initial_moisture(observations: SiteObservations, soil_hydraulics: SoilHydraulics) -> np.ndarray:
    """The start state that puts every cell at the mean content observed on the first survey date.

    The mean volumetric content of the first date's observations is taken
    as the content of every cell's root zone, and turned into the stored
    water the steps hold, millimetres above wilting point::

        moisture = (mean content - theta_wp) * root depth * 1000

    kept between empty and saturated. This is the start the recorded
    evaluation used in place of a spin-up; it is the same for every
    configuration of a site, so it does not favour one over another.

    Parameters
    ----------
    observations : SiteObservations
        The observations the run is scored against.
    soil_hydraulics : SoilHydraulics
        The run's soil, with a curve and the root depth.

    Returns
    -------
    ndarray (rows, cols), millimetres (mm)
        NaN where the soil is unknown.
    """
    soil_hydraulics.require_conductivity("compute_initial_moisture")
    mean_content = observations.vwc[observations.dates == observations.dates.min()].mean()
    moisture = (mean_content - soil_hydraulics.theta_wp) * soil_hydraulics.root_depth * 1000.0
    return np.clip(moisture, 0.0, soil_hydraulics.capacity + soil_hydraulics.free_capacity)


def t():
    """Hand-computed on a soil with wilting point 0.10 and saturation 0.45 over 0.3 m: the first date's mean sets
    the store, later dates do not, and the store stays between empty and saturated."""
    from terrasim2.f.compute_water_content import _hydraulics, compute_water_content

    h = _hydraulics()

    def observe(first: list[float]) -> SiteObservations:
        count = len(first) + 1
        return SiteObservations((2, 3), ["2024-01-02"] * len(first) + ["2024-01-09"], [0] * count, [0] * count, [0] * count, ["a"], [0.0] * count, [0.3] * count, first + [0.9])

    moisture = compute_initial_moisture(observe([0.2, 0.3]), h)
    assert moisture.shape == (2, 3) and np.allclose(moisture, (0.25 - 0.10) * 300.0)
    assert np.allclose(compute_water_content(moisture, h), 0.25), "read back, the cells hold the observed mean"
    assert np.allclose(compute_initial_moisture(observe([0.05]), h), 0.0), "drier than wilting point starts empty"
    assert np.allclose(compute_initial_moisture(observe([0.6]), h), 45.0 + 60.0), "wetter than saturation starts saturated"
