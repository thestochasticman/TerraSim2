import argparse
import json
import math
import os
from pathlib import Path

from calibration.f.compute_objective_value import OBJECTIVES, compute_objective_value
from calibration.f.cross_validate_grid import cross_validate_grid
from calibration.f.evaluate_grid import evaluate_grid
from calibration.f.fit_sensor_offsets import fit_sensor_offsets
from calibration.f.lookup_site_target import SITE_TARGETS, lookup_site_target
from calibration.f.read_grid_results import read_grid_results
from calibration.f.render_report import render_report
from calibration.f.score_by_layer import score_by_layer
from calibration.f.score_configuration import score_configuration
from calibration.k.parameter_grid import ParameterGrid

REPO = Path(__file__).resolve().parents[2]

# The values docs/evaluation.md records as tried by hand, now run as a full grid: 504 configurations.
DEFAULT_VALUES = {
    "lateral_multiplier": (1, 3, 10, 30),
    "aspect_strength": (0, 1, 2),
    "percolation_fraction": (0, 0.01, 0.05, 0.2, 0.5, 1),
    "cover_strength": (0, 0.5, 1, 2, 4, 6, 8),
}


def calibrate_site(
    stub: str,
    folder: Path,
    grid: ParameterGrid = ParameterGrid(DEFAULT_VALUES),
    step: str = "subsurface",
    n_folds: int = 4,
    objective: str = "kge",
    workers: int = 1,
    reuse: bool = False,
    fit_offsets: bool = False,
    sites_root: Path | None = None,
) -> dict:
    """Calibrate one site: run a grid, choose a configuration, and say how well the choice holds on data it did not see.

    Usage, from the repo root in the ``borevitz_lab`` environment:

        python -m calibration.f.calibrate_site tarrawarra --workers 8
        python -m calibration.f.calibrate_site mri --set aspect_strength=0,1 --set percolation_fraction=0,0.01
        python -m calibration.f.calibrate_site tarrawarra --reuse --objective nse
        python -m calibration.f.calibrate_site llara --step layered --set root_scale=0.1,0.3 --set percolation_fraction=0,0.05
        python -m calibration.f.calibrate_site llara --step layered --reuse --fit-offsets

    Results go to ``folder``: what ``evaluate_grid`` writes, plus
    ``report.json`` (this function's return value) and ``report.txt``
    (``render_report`` of it). With ``reuse`` the grid already in the
    folder is scored again without running anything, for another
    objective or number of periods.

    Parameters
    ----------
    stub : str
        A site with a scoring target (``lookup_site_target``).
    folder : Path
        Where the results go, or are, with ``reuse``.
    grid : ParameterGrid
        Ignored with ``reuse``.
    step : str
        The process run, as ``RunRequest.step``, or ``"layered"``, which
        scores the site's target by depth (``lookup_site_target(stub,
        layered=True)``). Ignored with ``reuse``.
    n_folds : int, dimensionless
        Consecutive periods of the record held out in turn.
    objective : str
        What a configuration is chosen by, one of ``OBJECTIVES``.
    workers : int, dimensionless
        Configurations run at once.
    reuse : bool
        Score the results already in ``folder``.
    fit_offsets : bool
        Fit one offset per sensor before choosing and scoring
        (``cross_validate_grid``); the ranking is then of adjusted
        scores. ``by_layer`` stays unadjusted, so the level error at
        each depth is still reported.
    sites_root : Path, optional
        Where the site's ``<stub>/model_inputs`` and
        ``<stub>/observations`` are, for sites not committed under
        ``data/dev_sites`` (the OzNet stations: the troi output folder).
        Ignored with ``reuse``.

    Returns
    -------
    dict
        ``stub``, ``step``, ``root_depth`` (m), ``n_configurations``,
        ``n_observations``, ``objective``, ``n_folds``, ``commit``,
        ``inputs_key``; ``in_sample``, ``folds``, ``held_out`` and
        ``n_distinct_chosen`` as ``cross_validate_grid`` gives them, each
        chosen configuration also spelled out under ``settings``;
        ``by_layer``, the in-sample choice's scores at each observed depth
        interval (``score_by_layer``); and ``ranking``, the ten best
        configurations in sample with their settings and scores. NaN scores are None, so the dict is valid JSON.
    """
    folder = Path(folder)
    if not reuse:
        located = {} if sites_root is None else {"inputs_folder": Path(sites_root) / stub / "model_inputs", "observations_folder": Path(sites_root) / stub / "observations"}
        evaluate_grid(lookup_site_target(stub, layered=step == "layered"), grid, folder, step=step, workers=workers, **located)
    results = read_grid_results(folder)
    if results["target"].stub != stub:
        raise ValueError(f"{folder} holds results for {results['target'].stub}, not {stub}")
    observations, modelled, configurations = results["observations"], results["modelled"], results["configurations"]
    validation = cross_validate_grid(observations, modelled, n_folds, objective, fit_offsets)
    validation["in_sample"]["settings"] = configurations[validation["in_sample"]["configuration"]]
    for fold in validation["folds"]:
        fold["settings"] = configurations[fold["configuration"]]
    scored = [score_configuration(observations, row + fit_sensor_offsets(observations, row)[0] if fit_offsets else row) for row in modelled]
    order = sorted(range(len(scored)), key=lambda c: compute_objective_value(scored[c], objective), reverse=True)
    report = {
        "stub": stub,
        "step": results["record"]["step"],
        "root_depth": results["target"].root_depth,
        "n_configurations": len(configurations),
        "n_observations": observations.n_points,
        "commit": results["record"]["commit"],
        "inputs_key": results["record"]["inputs_key"],
        **validation,
        "by_layer": score_by_layer(observations, modelled[validation["in_sample"]["configuration"]]),
        "ranking": [{"configuration": c, "settings": configurations[c], "scores": scored[c]} for c in order[:10]],
    }
    report = _replace_nan(report)
    (folder / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (folder / "report.txt").write_text(render_report(report) + "\n")
    return report


def _replace_nan(value):
    """The same nested structure with every NaN float as None."""
    if isinstance(value, dict):
        return {key: _replace_nan(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_nan(item) for item in value]
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _parse_values(assignments: list[str]) -> dict:
    """``["name=1,2", ...]`` as a dict of name to numbers; whole numbers stay ints."""
    values = {}
    for assignment in assignments:
        name, _, listed = assignment.partition("=")
        if not name or not listed:
            raise ValueError(f"--set takes name=value,value..., got {assignment!r}")
        values[name] = tuple(int(v) if v.strip().lstrip("-").isdigit() else float(v) for v in listed.split(","))
    return values


def t():
    """A two-configuration grid on Tarrawarra chooses aspect 2 by NSE and aspect 0 by KGE, writes both report files as
    valid JSON and text, and scoring the stored grid again gives the same report without running."""
    import tempfile

    folder = Path(tempfile.mkdtemp()) / "tarrawarra"
    grid = ParameterGrid({"aspect_strength": [0, 2], "percolation_fraction": [0.01]})
    report = calibrate_site("tarrawarra", folder, grid, n_folds=3, objective="nse")
    assert report["n_configurations"] == 2 and report["n_observations"] == 8644 and report["root_depth"] == 0.3
    assert report["in_sample"]["settings"] == {"aspect_strength": 2, "percolation_fraction": 0.01}, "the recorded setting has the better NSE"
    assert abs(report["in_sample"]["scores"]["kge"] - 0.732) < 6e-4, "the recorded Tarrawarra row"
    assert abs(report["in_sample"]["scores"]["within_date_r"] - 0.42) < 6e-3, "the recorded within-date r"
    assert len(report["folds"]) == 3 and sum(fold["n"] for fold in report["folds"]) == 8644 and report["held_out"]["n"] == 8644
    assert report["ranking"][0]["settings"] == report["in_sample"]["settings"] and len(report["ranking"]) == 2
    assert len(report["by_layer"]) == 1 and report["by_layer"][0]["depth_bottom"] == 0.3 and report["by_layer"][0]["scores"]["n"] == 8644
    assert json.loads((folder / "report.json").read_text()) == report
    assert (folder / "report.txt").read_text().startswith("tarrawarra: 2 configurations")
    stamp = (folder / "modelled.npy").stat().st_mtime_ns
    again = calibrate_site("tarrawarra", folder, n_folds=3, objective="nse", reuse=True)
    assert again == report and (folder / "modelled.npy").stat().st_mtime_ns == stamp
    by_kge = calibrate_site("tarrawarra", folder, n_folds=2, reuse=True)
    assert by_kge["objective"] == "kge" and len(by_kge["folds"]) == 2
    assert by_kge["in_sample"]["settings"]["aspect_strength"] == 0, "KGE prefers no aspect here: the objective decides the choice"
    offset = calibrate_site("tarrawarra", folder, n_folds=2, reuse=True, fit_offsets=True)
    assert offset["fit_offsets"] is True and offset["in_sample"]["unadjusted"]["n"] == 8644 and len(offset["in_sample"]["sensors"]) > 100
    assert all(sensor["offset"] is None for sensor in offset["in_sample"]["sensors"]), "no survey point has 30 readings, so nothing is adjusted"
    assert offset["in_sample"]["scores"] == by_kge["in_sample"]["scores"] and "offsets" in (folder / "report.txt").read_text()
    assert _parse_values(["aspect_strength=0,1,2", "percolation_fraction=0.01"]) == {"aspect_strength": (0, 1, 2), "percolation_fraction": (0.01,)}
    assert _replace_nan({"a": [float("nan"), 1.0]}) == {"a": [None, 1.0]}
    try:
        calibrate_site("mri", folder, reuse=True)
    except ValueError as err:
        assert "tarrawarra" in str(err)
    else:
        raise AssertionError("expected ValueError for another site's results")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calibrate one site over a grid of settings, with part of the record held out.")
    parser.add_argument("stub", help=f"one of {sorted(SITE_TARGETS)}, or oznet_<station>")
    parser.add_argument("--out", type=Path, default=None, help="results folder; $TERRASIM2_CALIBRATION/<stub> or .calibration/<stub> in the repo by default")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=V1,V2", help="values for one setting, replacing the default grid; repeat per setting")
    parser.add_argument("--step", default="subsurface", choices=("bucket", "routed", "subsurface", "layered"), help="layered scores the site's target by depth")
    parser.add_argument("--folds", type=int, default=4, help="consecutive periods held out in turn")
    parser.add_argument("--objective", default="kge", choices=OBJECTIVES)
    parser.add_argument("--workers", type=int, default=1, help="configurations run at once")
    parser.add_argument("--reuse", action="store_true", help="score the grid already in the folder without running")
    parser.add_argument("--fit-offsets", action="store_true", help="fit one offset per sensor on the observations each choice is made on; by-depth scores stay unadjusted")
    parser.add_argument("--sites-root", type=Path, default=None, help="folder holding <stub>/model_inputs and <stub>/observations, for sites outside data/dev_sites")
    args = parser.parse_args()
    out = args.out or Path(os.environ.get("TERRASIM2_CALIBRATION", REPO / ".calibration")) / (f"{args.stub}_layered" if args.step == "layered" else args.stub)
    chosen_grid = ParameterGrid(_parse_values(args.set) if args.set else DEFAULT_VALUES)
    print(render_report(calibrate_site(args.stub, out, chosen_grid, args.step, args.folds, args.objective, args.workers, args.reuse, args.fit_offsets, args.sites_root)))
    print(f"\nresults in {out}")
