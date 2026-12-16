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

# How a site is scored by depth, for the layered step: every probe interval within a 1 m root zone, each on its own.
LAYERED_SITE_TARGETS = {
    "mri": ScoringTarget("mri", 1.0, ((0.05, 0.15), (0.25, 0.35), (0.45, 0.55), (0.75, 0.85))),
    "llara": ScoringTarget("llara", 1.0, tuple((round(0.05 + 0.1 * i, 2), round(0.15 + 0.1 * i, 2)) for i in range(9))),
    "sasmas_stanley": ScoringTarget("sasmas_stanley", 1.0, ((0.0, 0.3), (0.0, 0.6), (0.0, 0.9))),
}

# An OzNet station (stub "oznet_<code>") is one profile: the 0-0.3 m probe for the one-store steps, and for the layered
# step the three 0.3 m probes to 0.9 m with whichever surface probe the station has.
OZNET_PREFIX = "oznet_"
OZNET_LAYERS = ((0.0, 0.3),)
OZNET_LAYERED_LAYERS = ((0.0, 0.05), (0.0, 0.07), (0.0, 0.08), (0.0, 0.3), (0.3, 0.6), (0.6, 0.9))


def lookup_site_target(stub: str, layered: bool = False) -> ScoringTarget:
    """How a validation site's runs are scored: its root depth and the observations compared.

    - Tarrawarra: 0.3 m roots against the 0–0.3 m TDR surveys.
    - Esdale: 0.1 m roots against the 0–0.076 m hand campaign; the
      loggers, which read 0–0.1 m, are left out.
    - MRI and Llara: 0.3 m roots against the mean of the 0.05–0.15,
      0.15–0.25 and 0.25–0.35 m probes per station-day.
    - SASMAS Stanley: 0.3 m roots against the 0–0.3 m probes.

    For the layered step, which reads each observation over its own
    depth, the sites with probes at several depths have a second target
    with 1 m of roots (``LAYERED_SITE_TARGETS``):

    - MRI: the probes centred at 0.1, 0.3, 0.5 and 0.8 m, which most
      profiles have.
    - Llara: the nine probes from 0.05–0.15 to 0.85–0.95 m.
    - SASMAS Stanley: the 0–0.3, 0–0.6 and 0–0.9 m probes.

    Parameters
    ----------
    stub : str
        A site with observations.
    layered : bool
        The target by depth, for the layered step.

    Returns
    -------
    ScoringTarget
    """
    if stub.startswith(OZNET_PREFIX) and len(stub) > len(OZNET_PREFIX):
        return ScoringTarget(stub, 1.0, OZNET_LAYERED_LAYERS) if layered else ScoringTarget(stub, 0.3, OZNET_LAYERS)
    targets = LAYERED_SITE_TARGETS if layered else SITE_TARGETS
    if stub not in targets:
        raise KeyError(f"no {'layered ' if layered else ''}scoring target for {stub!r}; known: {sorted(targets)}")
    return targets[stub]


def t1():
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
    for stub, target in LAYERED_SITE_TARGETS.items():
        assert lookup_site_target(stub, layered=True) is target and not target.average_layers
        selected = select_observations(load_site_observations(find_observations(stub)), target)
        present = {(round(a, 3), round(b, 3)) for a, b in zip(selected.depth_top.tolist(), selected.depth_bottom.tolist())}
        assert present == {(round(a, 3), round(b, 3)) for a, b in target.layers}, f"{stub}: every layer named has observations"
        assert target.layers[-1][1] <= target.root_depth
    assert len(set(select_observations(load_site_observations(find_observations("mri")), LAYERED_SITE_TARGETS["mri"]).station.tolist())) == 18
    try:
        lookup_site_target("tarrawarra", layered=True)
    except KeyError as err:
        assert "layered" in str(err)
    else:
        raise AssertionError("expected KeyError for a site without a layered target")
    try:
        lookup_site_target("nerrigundah")
    except KeyError as err:
        assert "nerrigundah" in str(err)
    else:
        raise AssertionError("expected KeyError for a site without observations")


def t2():
    """Any OzNet station has both targets, made from its stub."""
    one = lookup_site_target("oznet_y2")
    assert (one.stub, one.root_depth, one.layers) == ("oznet_y2", 0.3, ((0.0, 0.3),))
    layered = lookup_site_target("oznet_k10", layered=True)
    assert layered.root_depth == 1.0 and (0.6, 0.9) in layered.layers and (0.0, 0.05) in layered.layers and not layered.average_layers
    try:
        lookup_site_target("oznet_")
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError for a stub with no station")


def t():
    t1()
    t2()
