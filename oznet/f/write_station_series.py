import json
from pathlib import Path

import numpy as np

from oznet.k.station_series import StationSeries


def write_station_series(series: StationSeries, folder: Path) -> Path:
    """Write a station's daily series to a folder.

    The layout, versioned by ``StationSeries.FORMAT_VERSION``:

    - ``manifest.json``: ``version``, ``code``, ``start`` and ``end``
      (ISO dates), ``n_days`` and ``sensors`` (one dict per sensor, in
      the order of the arrays' first axis);
    - ``series.npz``: ``values`` float64 (S, D) and ``counts`` int32 (S, D).

    Parameters
    ----------
    series : StationSeries
    folder : Path
        Created if needed; its two files are replaced.

    Returns
    -------
    Path
        ``folder``.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "series.npz", values=series.values, counts=series.counts.astype(np.int32))
    manifest = {
        "version": StationSeries.FORMAT_VERSION,
        "code": series.code,
        "start": str(series.dates[0]) if series.n_days else None,
        "end": str(series.dates[-1]) if series.n_days else None,
        "n_days": series.n_days,
        "sensors": [sensor.to_dict() for sensor in series.sensors],
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return folder


def t():
    """Writes the two files with the series' shape and sensors in the manifest."""
    import tempfile

    from oznet.k.sensor import Sensor

    series = StationSeries("K1", ["2024-01-01", "2024-01-02"], [Sensor("soil_moisture", 0.0, 0.3, "%vol")], [[10.0, np.nan]], [[48, 0]])
    folder = write_station_series(series, Path(tempfile.mkdtemp()) / "k1")
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["version"] == 1 and manifest["code"] == "K1" and (manifest["start"], manifest["end"], manifest["n_days"]) == ("2024-01-01", "2024-01-02", 2)
    assert manifest["sensors"] == [{"variable": "soil_moisture", "depth_top": 0.0, "depth_bottom": 0.3, "units": "%vol"}]
    with np.load(folder / "series.npz") as held:
        assert held["values"].shape == (1, 2) and held["counts"].tolist() == [[48, 0]]
