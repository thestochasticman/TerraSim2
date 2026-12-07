import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from terrasim2.k.layer_profiles import LayerProfiles


def write_layer_profiles(profiles: LayerProfiles, folder: Path) -> Path:
    """Write layer profiles to a folder a plant model can read with NumPy and the standard library.

    The layout, versioned by ``LayerProfiles.FORMAT_VERSION``:

    - ``manifest.json``: ``version``, ``written_at``, ``start`` and
      ``end`` (ISO dates), ``n_days``, ``layer_bounds`` (m), ``row`` and
      ``col`` of each cell, ``units`` of every array,
      ``megapascals_per_joule_per_kilogram`` and ``meta``;
    - ``profiles.npz``: ``theta`` (T, L, K) m3 m-3, and the Campbell
      curve per layer and cell, ``theta_s`` (L, K) m3 m-3, ``psi_e``
      (L, K) J kg-1 and ``b`` (L, K).

    Parameters
    ----------
    profiles : LayerProfiles
    folder : Path
        Created if needed; its two files are replaced.

    Returns
    -------
    Path
        ``folder``.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "profiles.npz", theta=profiles.theta, theta_s=profiles.theta_s, psi_e=profiles.psi_e, b=profiles.b)
    manifest = {
        "version": LayerProfiles.FORMAT_VERSION,
        "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "start": str(profiles.dates[0]),
        "end": str(profiles.dates[-1]),
        "n_days": profiles.n_days,
        "layer_bounds": profiles.bounds.tolist(),
        "row": profiles.row.tolist(),
        "col": profiles.col.tolist(),
        "units": {"theta": "m3 m-3", "theta_s": "m3 m-3", "psi_e": "J kg-1", "b": "1", "layer_bounds": "m"},
        "megapascals_per_joule_per_kilogram": LayerProfiles.MEGAPASCALS_PER_JOULE_PER_KILOGRAM,
        "file": "profiles.npz",
        "meta": profiles.meta,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return folder


def t():
    """Writes the two files; the manifest gives the period, the layers, the cells and the units."""
    import tempfile

    from terrasim2.k.layer_profiles import _example

    folder = write_layer_profiles(_example(), Path(tempfile.mkdtemp()) / "profiles")
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["version"] == 1 and (manifest["start"], manifest["end"], manifest["n_days"]) == ("2024-01-01", "2024-01-02", 2)
    assert manifest["layer_bounds"] == [0.0, 0.1, 0.3] and manifest["row"] == [3, 5] and manifest["col"] == [4, 6]
    assert manifest["units"]["psi_e"] == "J kg-1" and manifest["megapascals_per_joule_per_kilogram"] == 0.001 and manifest["meta"] == {"site": "example"}
    with np.load(folder / "profiles.npz") as held:
        assert held["theta"].shape == (2, 2, 2) and held["psi_e"].shape == (2, 2)
