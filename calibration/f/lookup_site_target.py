from calibration.k.scoring_target import ScoringTarget

_ROOT_ZONE = ((0.05, 0.15), (0.15, 0.25), (0.25, 0.35))

# How each validation site is scored, as recorded in docs/evaluation.md.
SITE_TARGETS = {
    "tarrawarra": ScoringTarget("tarrawarra", 0.3, ((0.0, 0.3),)),
    "esdale": ScoringTarget("esdale", 0.1, ((0.0, 0.076),)),
    "mri": ScoringTarget("mri", 0.3, _ROOT_ZONE, average_layers=True),
    "llara": ScoringTarget("llara", 0.3, _ROOT_ZONE, average_layers=True),
    "sasmas_stanley": ScoringTarget("sasmas_stanley", 0.3, ((0.0, 0.3),)),
}


def lookup_site_target(stub: str) -> ScoringTarget:
    """How a validation site's runs are scored: its root depth and the observations compared.

    - Tarrawarra: 0.3 m roots against the 0–0.3 m TDR surveys.
    - Esdale: 0.1 m roots against the 0–0.076 m hand campaign; the
      loggers, which read 0–0.1 m, are left out.
    - MRI and Llara: 0.3 m roots against the mean of the 0.05–0.15,
      0.15–0.25 and 0.25–0.35 m probes per station-day.
    - SASMAS Stanley: 0.3 m roots against the 0–0.3 m probes.

    Parameters
    ----------
    stub : str
        A site with observations.

    Returns
    -------
    ScoringTarget
    """
    if stub not in SITE_TARGETS:
        raise KeyError(f"no scoring target for {stub!r}; known: {sorted(SITE_TARGETS)}")
    return SITE_TARGETS[stub]


def t():
    """Every target selects the number of observations docs/evaluation.md records for it, and an unknown site is refused."""
    from app.api.f.find_observations import find_observations
    from calibration.f.select_observations import select_observations
    from terrasim2.f.load_site_observations import load_site_observations

    recorded = {"tarrawarra": 8644, "esdale": 560, "mri": 5420}
    for stub, target in SITE_TARGETS.items():
        assert lookup_site_target(stub) is target and target.stub == stub
        selected = select_observations(load_site_observations(find_observations(stub)), target)
        assert selected.n_points > 0
        if stub in recorded:
            assert selected.n_points == recorded[stub], f"{stub}: {selected.n_points} selected, {recorded[stub]} recorded"
    mri = select_observations(load_site_observations(find_observations("mri")), SITE_TARGETS["mri"])
    assert len(set(mri.station.tolist())) == 4, "4 of 18 profiles have all three layers"
    try:
        lookup_site_target("nerrigundah")
    except KeyError as err:
        assert "nerrigundah" in str(err)
    else:
        raise AssertionError("expected KeyError for a site without observations")
