import json
from pathlib import Path

import numpy as np

from terrasim2.k.layer_profiles import LayerProfiles


def load_layer_profiles(folder: Path) -> LayerProfiles:
    """Read a folder written by ``write_layer_profiles`` back into LayerProfiles.

    Needs only NumPy and the standard library. Refuses a manifest whose
    version is not ``LayerProfiles.FORMAT_VERSION``.

    Parameters
    ----------
    folder : Path
        Contains manifest.json and the array file it names.

    Returns
    -------
    LayerProfiles
    """
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text())
    version = manifest.get("version")
    if version != LayerProfiles.FORMAT_VERSION:
        raise ValueError(f"layer profiles at {folder} are format version {version}; this reader needs {LayerProfiles.FORMAT_VERSION}")
    with np.load(folder / manifest["file"]) as held:
        arrays = {name: held[name] for name in ("theta", "theta_s", "psi_e", "b")}
    dates = np.datetime64(manifest["start"], "D") + np.arange(manifest["n_days"])
    return LayerProfiles(dates, manifest["layer_bounds"], manifest["row"], manifest["col"], meta=manifest.get("meta"), **arrays)


def t():
    """What was written comes back equal, NaN included; another version is refused."""
    import tempfile

    from terrasim2.f.write_layer_profiles import write_layer_profiles
    from terrasim2.k.layer_profiles import _example

    profiles = _example()
    folder = write_layer_profiles(profiles, Path(tempfile.mkdtemp()) / "profiles")
    back = load_layer_profiles(folder)
    assert np.array_equal(back.dates, profiles.dates) and np.array_equal(back.bounds, profiles.bounds) and np.array_equal(back.row, profiles.row) and np.array_equal(back.col, profiles.col)
    for name in ("theta", "theta_s", "psi_e", "b"):
        assert np.array_equal(getattr(back, name), getattr(profiles, name), equal_nan=True), name
    assert back.meta == profiles.meta
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["version"] = 99
    (folder / "manifest.json").write_text(json.dumps(manifest))
    try:
        load_layer_profiles(folder)
    except ValueError as err:
        assert "version" in str(err)
    else:
        raise AssertionError("expected ValueError for another format version")
