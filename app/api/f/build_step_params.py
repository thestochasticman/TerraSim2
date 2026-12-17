from app.api.k.run_request import RunRequest
from terrasim2.k.bucket_model_params import BucketModelParams
from terrasim2.k.subsurface_bucket_params import SubsurfaceBucketParams


def build_step_params(request: RunRequest) -> BucketModelParams | SubsurfaceBucketParams:
    """The parameter object a request's step takes, filled from the request.

    Parameters
    ----------
    request : RunRequest

    Returns
    -------
    BucketModelParams or SubsurfaceBucketParams
        The subsurface step's parameters for ``step == "subsurface"``; the
        bucket parameters, which the routed step shares, otherwise.
    """
    if request.step == "subsurface":
        return SubsurfaceBucketParams(
            stress_exponent=request.stress_exponent,
            percolation_fraction=request.percolation_fraction,
            rain_hours=request.rain_hours,
            lateral_multiplier=request.lateral_multiplier,
            aspect_strength=request.aspect_strength,
        )
    return BucketModelParams(stress_exponent=request.stress_exponent)


def t():
    """Each step gets its own parameter class, carrying the request's values."""
    plain = build_step_params(RunRequest(stub="x", stress_exponent=2.0))
    assert isinstance(plain, BucketModelParams) and plain.stress_exponent == 2.0
    assert isinstance(build_step_params(RunRequest(stub="x", step="routed")), BucketModelParams)
    sub = build_step_params(RunRequest(stub="x", step="subsurface", percolation_fraction=0.5, rain_hours=6, lateral_multiplier=3, aspect_strength=2))
    assert isinstance(sub, SubsurfaceBucketParams)
    assert (sub.percolation_fraction, sub.rain_hours, sub.lateral_multiplier, sub.aspect_strength) == (0.5, 6, 3, 2)
