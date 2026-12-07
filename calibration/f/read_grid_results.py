import json
from pathlib import Path

import numpy as np

from calibration.f.evaluate_grid import FORMAT_VERSION
from calibration.k.scoring_target import ScoringTarget
from terrasim2.f.load_site_observations import load_site_observations


def read_grid_results(folder: Path) -> dict:
    """What ``evaluate_grid`` wrote to a folder.

    Parameters
    ----------
    folder : Path

    Returns
    -------
    dict
        ``record`` (the contents of ``grid.json``), ``target``
        (ScoringTarget), ``configurations`` (list of dict),
        ``observations`` (SiteObservations) and ``modelled`` (ndarray
        (C, N), m3 m-3), the configurations and ``modelled``'s first axis
        in the same order.

    Raises
    ------
    ValueError
        For another format version, or arrays that do not fit together.
    """
    folder = Path(folder)
    record = json.loads((folder / "grid.json").read_text())
    if record.get("version") != FORMAT_VERSION:
        raise ValueError(f"{folder} holds grid results version {record.get('version')}, this code reads version {FORMAT_VERSION}")
    observations = load_site_observations(folder / "observations")
    modelled = np.load(folder / "modelled.npy")
    if modelled.shape != (len(record["configurations"]), observations.n_points):
        raise ValueError(f"modelled.npy has shape {modelled.shape}, expected ({len(record['configurations'])}, {observations.n_points})")
    return {
        "record": record,
        "target": ScoringTarget.from_dict(record["target"]),
        "configurations": record["configurations"],
        "observations": observations,
        "modelled": modelled,
    }


def t():
    """Reads back what a small grid wrote, and refuses another version."""
    import tempfile

    from calibration.f.evaluate_grid import evaluate_grid
    from calibration.f.lookup_site_target import lookup_site_target
    from calibration.k.parameter_grid import ParameterGrid

    folder = evaluate_grid(lookup_site_target("tarrawarra"), ParameterGrid({"aspect_strength": [0, 1]}), Path(tempfile.mkdtemp()) / "r")
    results = read_grid_results(folder)
    assert results["target"] == lookup_site_target("tarrawarra") and results["configurations"] == [{"aspect_strength": 0}, {"aspect_strength": 1}]
    assert results["modelled"].shape == (2, results["observations"].n_points) and np.isfinite(results["modelled"]).all()
    record = json.loads((folder / "grid.json").read_text())
    record["version"] = FORMAT_VERSION + 1
    (folder / "grid.json").write_text(json.dumps(record))
    try:
        read_grid_results(folder)
    except ValueError as err:
        assert "version" in str(err)
    else:
        raise AssertionError("expected ValueError for another format version")
