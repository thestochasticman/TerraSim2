import argparse
import math
from pathlib import Path

from terrasim2.f.compute_layer_profiles import compute_layer_profiles
from terrasim2.f.load_model_inputs import load_model_inputs
from terrasim2.f.write_layer_profiles import write_layer_profiles
from terrasim2.k.layered_bucket_params import LayeredBucketParams


def export_layer_profiles(
    inputs_folder: Path,
    out_folder: Path,
    cells: list[tuple[int, int]],
    root_depth: float = 1.0,
    params: LayeredBucketParams = LayeredBucketParams(),
    initial_fullness: float = 0.5,
) -> Path:
    """Run the layered step on a site's prepared inputs and write chosen cells' layer profiles for a plant model.

    Usage:
        python -m terrasim2.f.export_layer_profiles <model_inputs folder> <out folder> --cell ROW,COL [--cell ROW,COL ...]
            [--root-depth 1.0] [--initial-fullness 0.5] [--root-scale M] [--percolation-fraction F]
            [--lateral-multiplier X] [--aspect-strength X] [--rain-hours H] [--stress-exponent X]

    ``load_model_inputs`` then ``compute_layer_profiles`` then
    ``write_layer_profiles``. The inputs' vegetation is not applied: the
    demand is the reference evapotranspiration everywhere.

    Parameters
    ----------
    inputs_folder : Path
        A prepared ``model_inputs`` folder with soil layers.
    out_folder : Path
        Where ``manifest.json`` and ``profiles.npz`` go.
    cells : list of (row, col), dimensionless
        The cells to keep.
    root_depth : float, m
        The depth of the column exported.
    params : LayeredBucketParams
    initial_fullness : float, dimensionless
        The start fraction of every layer's plant store, in [0, 1].

    Returns
    -------
    Path
        ``out_folder``.
    """
    if not cells:
        raise ValueError("name at least one cell")
    inputs = load_model_inputs(Path(inputs_folder))
    row, col = zip(*cells)
    profiles = compute_layer_profiles(inputs, root_depth, params, row, col, initial_fullness)
    profiles.meta["inputs_folder"] = str(inputs_folder)
    return write_layer_profiles(profiles, Path(out_folder))


def _parse_cell(text: str) -> tuple[int, int]:
    row, col = text.split(",")
    return int(row), int(col)


def t():
    """Two cells of the example site are written and read back with the layers down to the root depth asked for;
    no cells is refused."""
    import tempfile

    from terrasim2.f.load_layer_profiles import load_layer_profiles

    inputs_folder = Path(__file__).resolve().parents[2] / "data" / "dev_sites" / "example" / "model_inputs"
    shape = load_model_inputs(inputs_folder).grid.shape
    cells = [(shape[0] // 2, shape[1] // 2), (shape[0] // 3, shape[1] // 3)]
    out = export_layer_profiles(inputs_folder, Path(tempfile.mkdtemp()) / "profiles", cells, root_depth=0.3, params=LayeredBucketParams(root_scale=0.2))
    profiles = load_layer_profiles(out)
    assert profiles.n_cells == 2 and profiles.bounds.tolist() == [0.0, 0.05, 0.15, 0.3] and list(zip(profiles.row.tolist(), profiles.col.tolist())) == cells
    assert profiles.meta["inputs_folder"] == str(inputs_folder) and profiles.meta["params"]["root_scale"] == 0.2
    assert _parse_cell("12,7") == (12, 7)
    try:
        export_layer_profiles(inputs_folder, out, [])
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for no cells")


if __name__ == "__main__":
    defaults = LayeredBucketParams()
    parser = argparse.ArgumentParser(description="Write daily water content per soil layer at chosen cells, with each layer's Campbell curve.")
    parser.add_argument("inputs_folder", type=Path)
    parser.add_argument("out_folder", type=Path)
    parser.add_argument("--cell", action="append", type=_parse_cell, default=[], metavar="ROW,COL", help="a cell to keep; repeat for more")
    parser.add_argument("--root-depth", type=float, default=1.0, help="m")
    parser.add_argument("--initial-fullness", type=float, default=0.5)
    parser.add_argument("--root-scale", type=float, default=math.inf, help="m; even roots by default")
    parser.add_argument("--percolation-fraction", type=float, default=defaults.percolation_fraction)
    parser.add_argument("--lateral-multiplier", type=float, default=defaults.lateral_multiplier)
    parser.add_argument("--aspect-strength", type=float, default=defaults.aspect_strength)
    parser.add_argument("--rain-hours", type=float, default=defaults.rain_hours)
    parser.add_argument("--stress-exponent", type=float, default=defaults.stress_exponent)
    args = parser.parse_args()
    chosen = LayeredBucketParams(
        stress_exponent=args.stress_exponent,
        percolation_fraction=args.percolation_fraction,
        rain_hours=args.rain_hours,
        lateral_multiplier=args.lateral_multiplier,
        aspect_strength=args.aspect_strength,
        root_scale=args.root_scale,
    )
    written = export_layer_profiles(args.inputs_folder, args.out_folder, args.cell, args.root_depth, chosen, args.initial_fullness)
    print(f"wrote {written}")
