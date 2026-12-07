import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LayeredBucketParams:
    """Tunable parameters of the layered bucket step.

    The first five are the subsurface bucket step's, with the same meaning.

    Attributes
    ----------
    stress_exponent : float, dimensionless
        A layer gives up water at its share of the demand times
        ``(its plant store's fullness) ** stress_exponent``. Positive.
    percolation_fraction : float, dimensionless
        The share of the bottom layer's conductivity that acts straight
        down out of the root zone: 0 for an impermeable base, 1 for free
        drainage. In [0, 1].
    rain_hours : float, hours
        How long the day's rain is taken to fall; sets the day's
        infiltration limit at the surface. Positive.
    lateral_multiplier : float, dimensionless
        How many times the matrix conductivity the conductivity along the
        slope is. Positive.
    aspect_strength : float, dimensionless
        Demand is the reference evapotranspiration times the terrain's
        ``solar_ratio`` to this power. Non-negative.
    root_scale : float, m
        How fast root density falls with depth: the density at depth z is
        proportional to ``exp(-z / root_scale)``, and a layer's share of
        the demand is its share of the roots within the root depth.
        Infinity, the default, spreads roots evenly, so a layer's share
        is its share of the depth. Positive.
    """

    stress_exponent: float = 1.0
    percolation_fraction: float = 0.0
    rain_hours: float = 24.0
    lateral_multiplier: float = 1.0
    aspect_strength: float = 0.0
    root_scale: float = math.inf

    def __post_init__(self):
        if not self.stress_exponent > 0:
            raise ValueError(f"stress_exponent must be positive, got {self.stress_exponent}")
        if not 0 <= self.percolation_fraction <= 1:
            raise ValueError(f"percolation_fraction must be within [0, 1], got {self.percolation_fraction}")
        if not self.rain_hours > 0:
            raise ValueError(f"rain_hours must be positive, got {self.rain_hours}")
        if not self.lateral_multiplier > 0:
            raise ValueError(f"lateral_multiplier must be positive, got {self.lateral_multiplier}")
        if not self.aspect_strength >= 0:
            raise ValueError(f"aspect_strength must be non-negative, got {self.aspect_strength}")
        if not self.root_scale > 0:
            raise ValueError(f"root_scale must be positive, got {self.root_scale}")


def t():
    """Defaults match the subsurface step's with roots spread evenly; each bound is enforced; the object is frozen."""
    p = LayeredBucketParams()
    assert (p.stress_exponent, p.percolation_fraction, p.rain_hours, p.lateral_multiplier, p.aspect_strength) == (1.0, 0.0, 24.0, 1.0, 0.0)
    assert p.root_scale == math.inf and LayeredBucketParams(root_scale=0.15).root_scale == 0.15
    for bad in (dict(stress_exponent=0.0), dict(percolation_fraction=1.5), dict(rain_hours=0.0), dict(lateral_multiplier=0.0), dict(aspect_strength=-0.5), dict(root_scale=0.0)):
        try:
            LayeredBucketParams(**bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
    try:
        p.root_scale = 1.0  # type: ignore[misc]
    except AttributeError:
        pass
    else:
        raise AssertionError("expected params to be frozen")
