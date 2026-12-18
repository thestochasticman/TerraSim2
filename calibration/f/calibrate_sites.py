import argparse
import csv
import json
import os
from pathlib import Path

from calibration.f.calibrate_site import DEFAULT_VALUES, _parse_values, calibrate_site
from calibration.f.compute_objective_value import OBJECTIVES
from calibration.k.parameter_grid import ParameterGrid

REPO = Path(__file__).resolve().parents[2]
KEPT = ("kge", "nse", "bias", "ubrmse", "per_station_r")


def calibrate_sites(
    stubs: list[str],
    folder: Path,
    grid: ParameterGrid = ParameterGrid(DEFAULT_VALUES),
    step: str = "subsurface",
    n_folds: int = 4,
    objective: str = "kge",
    workers: int = 1,
    reuse: bool = False,
    fit_offsets: bool = False,
    sites_root: Path | None = None,
) -> list[dict]:
    """Calibrate many sites one after another with the same grid and gather one row per site.

    Usage, from the repo root in the ``borevitz_lab`` environment:

        python -m calibration.f.calibrate_sites --table data/oznet_sites.csv --step layered --fit-offsets \\
            --set percolation_fraction=0,0.05 --set root_scale=0.1,0.3 --sites-root <troi out_dir> --out <folder> --workers 16
        python -m calibration.f.calibrate_sites mri llara --reuse --out <folder>

    Each site goes through ``calibrate_site`` into ``{folder}/{stub}``,
    so its own report is there as usual. A site that cannot be
    calibrated (no inputs, no observations in the target's layers) is
    reported and left out. ``{folder}/summary.json`` holds the rows
    returned and ``summary.txt`` a table of them.

    Parameters
    ----------
    stubs : list of str
        Sites with a scoring target.
    folder : Path
        Where each site's results folder and the summary go.
    grid, step, n_folds, objective, workers, reuse, fit_offsets, sites_root
        As ``calibrate_site``.

    Returns
    -------
    list of dict
        Per site calibrated: ``stub``, ``n_observations``, ``settings``
        (chosen in sample), ``n_distinct_chosen``, ``in_sample`` and
        ``held_out`` (each ``kge``, ``nse``, ``bias``, ``ubrmse``,
        ``per_station_r``; with offsets when ``fit_offsets``), and with
        offsets also ``unadjusted`` (the same scores without them) and
        ``mean_offset_size`` (m3 m-3, over the sensors fitted).
    """
    folder = Path(folder)
    rows = []
    for stub in stubs:
        try:
            report = calibrate_site(stub, folder / stub, grid, step, n_folds, objective, workers, reuse, fit_offsets, sites_root)
        except (FileNotFoundError, KeyError, ValueError) as err:
            print(f"{stub}: skipped ({type(err).__name__}: {err})", flush=True)
            continue
        row = {
            "stub": stub,
            "n_observations": report["n_observations"],
            "settings": report["in_sample"]["settings"],
            "n_distinct_chosen": report["n_distinct_chosen"],
            "in_sample": {name: report["in_sample"]["scores"][name] for name in KEPT},
            "held_out": {name: report["held_out"][name] for name in KEPT},
        }
        if fit_offsets:
            fitted = [abs(sensor["offset"]) for sensor in report["in_sample"]["sensors"] if sensor["offset"] is not None]
            row["unadjusted"] = {name: report["in_sample"]["unadjusted"][name] for name in KEPT}
            row["mean_offset_size"] = sum(fitted) / len(fitted) if fitted else None
        rows.append(row)
        print(f"{stub}: held-out {objective} {_render(row['held_out'].get(objective))}", flush=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n")
    (folder / "summary.txt").write_text(_render_summary(rows) + "\n")
    return rows


def _render(value) -> str:
    return "–" if value is None else f"{value:+.3f}"


def _render_summary(rows: list[dict]) -> str:
    """One line per site: the held-out scores, the unadjusted ones when present, and the chosen settings."""
    groups = [("held_out", "held out")] + ([("unadjusted", "no offsets")] if rows and "unadjusted" in rows[0] else [])
    header = f"{'site':<18}{'n':>8}" + "".join(f"{label + ' ' + name:>26}" for key, label in groups for name in KEPT) + "  chosen"
    lines = [header]
    for row in rows:
        settings = ", ".join(f"{name} {value}" for name, value in row["settings"].items()) or "defaults"
        lines.append(f"{row['stub']:<18}{row['n_observations']:>8}" + "".join(f"{_render(row[key][name]):>26}" for key, _ in groups for name in KEPT) + f"  {settings}")
    return "\n".join(lines)


def _read_stubs(table: Path) -> list[str]:
    with open(table, newline="") as f:
        return [row["stub"] for row in csv.DictReader(f)]


def t():
    """Tarrawarra and a site that does not exist: one row, the other skipped; the summary files are written and
    scoring again from the stored grid gives the same rows."""
    import tempfile

    folder = Path(tempfile.mkdtemp())
    grid = ParameterGrid({"aspect_strength": [0, 2], "percolation_fraction": [0.01]})
    rows = calibrate_sites(["tarrawarra", "oznet_nowhere"], folder, grid, n_folds=2, objective="nse")
    assert [row["stub"] for row in rows] == ["tarrawarra"] and rows[0]["n_observations"] == 8644
    assert rows[0]["settings"] == {"aspect_strength": 2, "percolation_fraction": 0.01} and set(rows[0]["held_out"]) == set(KEPT)
    assert "unadjusted" not in rows[0] and (folder / "tarrawarra" / "report.json").exists()
    assert json.loads((folder / "summary.json").read_text()) == rows
    text = (folder / "summary.txt").read_text()
    assert text.splitlines()[1].startswith("tarrawarra") and "aspect_strength 2" in text and "no offsets" not in text
    again = calibrate_sites(["tarrawarra"], folder, n_folds=2, objective="nse", reuse=True, fit_offsets=True)
    assert again[0]["held_out"] == rows[0]["held_out"] and again[0]["mean_offset_size"] is None, "no survey point has enough readings for an offset"
    assert "no offsets" in (folder / "summary.txt").read_text()
    table = folder / "sites.csv"
    table.write_text("stub,site\na,A\nb,B\n")
    assert _read_stubs(table) == ["a", "b"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calibrate many sites with one grid and summarise them.")
    parser.add_argument("stubs", nargs="*")
    parser.add_argument("--table", type=Path, default=None, help="a site table whose every stub is calibrated, when no stubs are named")
    parser.add_argument("--out", type=Path, default=None, help="results folder; $TERRASIM2_CALIBRATION or .calibration in the repo by default")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=V1,V2")
    parser.add_argument("--step", default="subsurface", choices=("bucket", "routed", "subsurface", "layered"))
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--objective", default="kge", choices=OBJECTIVES)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--fit-offsets", action="store_true")
    parser.add_argument("--sites-root", type=Path, default=None)
    args = parser.parse_args()
    chosen_stubs = args.stubs or (_read_stubs(args.table) if args.table else [])
    if not chosen_stubs:
        parser.error("name sites or give --table")
    out = args.out or Path(os.environ.get("TERRASIM2_CALIBRATION", REPO / ".calibration"))
    done = calibrate_sites(chosen_stubs, out, ParameterGrid(_parse_values(args.set) if args.set else DEFAULT_VALUES), args.step, args.folds, args.objective, args.workers, args.reuse, args.fit_offsets, args.sites_root)
    print(_render_summary(done))
    print(f"\n{len(done)} of {len(chosen_stubs)} sites; results in {out}")
