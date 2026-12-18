import json
import multiprocessing
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.api.f.find_inputs import find_inputs
from app.api.f.find_observations import find_observations
from app.api.f.read_inputs_key import read_inputs_key
from app.api.k.run_request import RunRequest
from calibration.f.read_git_commit import read_git_commit
from calibration.f.run_configuration import run_configuration
from calibration.f.run_layered_configuration import run_layered_configuration
from calibration.f.select_observations import select_observations
from calibration.k.parameter_grid import ParameterGrid
from calibration.k.scoring_target import ScoringTarget
from terrasim2.f.load_site_observations import load_site_observations
from terrasim2.f.write_site_observations import write_site_observations

# The layout of a results folder; raise when it changes.
FORMAT_VERSION = 1


def evaluate_grid(
    target: ScoringTarget,
    grid: ParameterGrid,
    folder: Path,
    step: str = "subsurface",
    workers: int = 1,
    inputs_folder: Path | None = None,
    observations_folder: Path | None = None,
) -> Path:
    """Run every configuration of a grid at a site and keep what each says at the observations.

    Each configuration is one ``run_configuration`` at the target's root
    depth, or with ``step="layered"`` one ``run_layered_configuration``,
    which reads every observation over its own depth interval. What is kept is enough to score, choose and hold out later
    without running anything again, and to say exactly what was run:

    - ``observations/``: the observations scored, as ``write_site_observations`` writes them;
    - ``modelled.npy``: float64 (C, N), each configuration's content at each observation, m3 m-3;
    - ``grid.json``: the format version, target, step, the grid's values,
      the configurations in the order of ``modelled``'s first axis, the
      inputs' key, the repository's commit, when it finished and how long
      it took.

    Parameters
    ----------
    target : ScoringTarget
    grid : ParameterGrid
    folder : Path
        Where the results go. Created; existing results there are replaced.
    step : str
        The process every configuration runs: as ``RunRequest.step``, or
        ``"layered"`` for the layered bucket step.
    workers : int, dimensionless
        Configurations run at once, each in its own process.
    inputs_folder, observations_folder : Path, optional
        The site's prepared folders; found by the target's stub among the
        committed sites by default.

    Returns
    -------
    Path
        ``folder``.
    """
    if workers < 1:
        raise ValueError(f"workers must be at least 1, got {workers}")
    inputs_folder = Path(inputs_folder) if inputs_folder is not None else find_inputs(target.stub)
    observations_folder = Path(observations_folder) if observations_folder is not None else find_observations(target.stub)
    observations = select_observations(load_site_observations(observations_folder), target)
    configurations = grid.list_configurations()
    jobs = []
    for configuration in configurations:
        request_settings, layered_settings = ParameterGrid.split_configuration(configuration)
        if layered_settings and step != "layered":
            raise ValueError(f"{sorted(layered_settings)} belong to the layered step, not {step!r}")
        request = RunRequest(**{"stub": target.stub, "step": "subsurface" if step == "layered" else step, **request_settings, "root_depth": target.root_depth})
        jobs.append((request, observations, inputs_folder, layered_settings) if step == "layered" else (request, observations, inputs_folder))
    run = _run_layered_job if step == "layered" else run_configuration
    started = time.monotonic()
    if workers == 1:
        rows = [run(*job) for job in jobs]
    else:
        with multiprocessing.get_context("spawn").Pool(workers) as pool:
            rows = pool.starmap(run, jobs, chunksize=1)
    seconds = time.monotonic() - started
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_site_observations(observations, folder / "observations")
    np.save(folder / "modelled.npy", np.stack(rows))
    record = {
        "version": FORMAT_VERSION,
        "target": target.to_dict(),
        "step": step,
        "values": {name: list(candidates) for name, candidates in grid.values.items()},
        "configurations": configurations,
        "inputs_key": read_inputs_key(inputs_folder),
        "commit": read_git_commit(Path(__file__).resolve().parent),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seconds": round(seconds, 1),
        "workers": workers,
    }
    (folder / "grid.json").write_text(json.dumps(record, indent=2) + "\n")
    return folder


def _run_layered_job(request: RunRequest, observations, inputs_folder: Path, layered_settings: dict) -> np.ndarray:
    """One layered configuration, its own settings passed by name."""
    return run_layered_configuration(request, observations, inputs_folder, **layered_settings)


def t():
    """A small grid on Tarrawarra writes one row per configuration in order, the same with two workers as with one,
    and the row for the recorded setting scores as recorded."""
    import tempfile

    from calibration.f.lookup_site_target import lookup_site_target
    from terrasim2.f.score_pairs import score_pairs

    target = lookup_site_target("tarrawarra")
    grid = ParameterGrid({"aspect_strength": [0, 2], "percolation_fraction": [0.01]})
    one = evaluate_grid(target, grid, Path(tempfile.mkdtemp()) / "one")
    two = evaluate_grid(target, grid, Path(tempfile.mkdtemp()) / "two", workers=2)
    record = json.loads((one / "grid.json").read_text())
    assert record["version"] == FORMAT_VERSION and record["step"] == "subsurface" and record["target"] == target.to_dict()
    assert record["configurations"] == [{"aspect_strength": 0, "percolation_fraction": 0.01}, {"aspect_strength": 2, "percolation_fraction": 0.01}]
    assert record["inputs_key"].startswith("v") and record["seconds"] > 0
    modelled = np.load(one / "modelled.npy")
    observations = load_site_observations(one / "observations")
    assert modelled.shape == (2, observations.n_points) and observations.n_points == 8644
    assert np.array_equal(modelled, np.load(two / "modelled.npy")), "the order and the values do not depend on the workers"
    scores = score_pairs(observations.vwc, modelled[1])
    assert abs(scores["nse"] - 0.588) < 6e-4 and abs(scores["kge"] - 0.732) < 6e-4
    assert score_pairs(observations.vwc, modelled[0])["nse"] != scores["nse"], "aspect changes the run"
    shallow = ScoringTarget("tarrawarra", 0.05, ((0.0, 0.3),))
    layered = evaluate_grid(shallow, ParameterGrid({"percolation_fraction": [0.01], "root_scale": [0.1, 0.3]}), Path(tempfile.mkdtemp()) / "layered", step="layered")
    single = evaluate_grid(shallow, ParameterGrid({"percolation_fraction": [0.01]}), Path(tempfile.mkdtemp()) / "single")
    rows = np.load(layered / "modelled.npy")
    assert json.loads((layered / "grid.json").read_text())["step"] == "layered" and rows.shape[0] == 2
    assert np.allclose(rows[0], np.load(single / "modelled.npy")[0], atol=1e-9) and np.allclose(rows[0], rows[1]), "0.05 m is one layer, so the layered step is the subsurface step and the root scale does nothing"
    try:
        evaluate_grid(target, ParameterGrid({"root_scale": [0.1]}), one)
    except ValueError as err:
        assert "layered" in str(err)
    else:
        raise AssertionError("expected ValueError for a layered setting on another step")
    try:
        evaluate_grid(target, grid, one, workers=0)
    except ValueError as err:
        assert "workers" in str(err)
    else:
        raise AssertionError("expected ValueError for no workers")
