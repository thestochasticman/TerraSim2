import json
from pathlib import Path

import numpy as np

from oznet.k.sensor import Sensor
from oznet.k.station_series import StationSeries


def load_station_series(folder: Path) -> StationSeries:
    """Read a station's daily series from the folder ``write_station_series`` wrote.

    Parameters
    ----------
    folder : Path

    Returns
    -------
    StationSeries

    Raises
    ------
    ValueError
        For another format version.
    """
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text())
    if manifest.get("version") != StationSeries.FORMAT_VERSION:
        raise ValueError(f"{folder} holds station series version {manifest.get('version')}, this code reads version {StationSeries.FORMAT_VERSION}")
    with np.load(folder / "series.npz") as held:
        values, counts = held["values"], held["counts"]
    dates = np.datetime64(manifest["start"], "D") + np.arange(manifest["n_days"]) if manifest["n_days"] else np.empty(0, dtype="datetime64[D]")
    return StationSeries(manifest["code"], dates, [Sensor.from_dict(entry) for entry in manifest["sensors"]], values, counts)


def t():
    """What was written comes back equal, NaN included; another version is refused."""
    import tempfile

    from oznet.f.write_station_series import write_station_series

    sensors = [Sensor("soil_moisture", 0.0, 0.3, "%vol"), Sensor("suction", 0.125, 0.175, "kPa")]
    series = StationSeries("K1", ["2024-01-01", "2024-01-02", "2024-01-03"], sensors, [[10.0, np.nan, 12.0], [600.0, 580.0, np.nan]], [[48, 0, 47], [48, 48, 0]])
    folder = write_station_series(series, Path(tempfile.mkdtemp()) / "k1")
    back = load_station_series(folder)
    assert back.code == "K1" and back.sensors == sensors and np.array_equal(back.dates, series.dates)
    assert np.array_equal(back.values, series.values, equal_nan=True) and np.array_equal(back.counts, series.counts)
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["version"] = 99
    (folder / "manifest.json").write_text(json.dumps(manifest))
    try:
        load_station_series(folder)
    except ValueError as err:
        assert "version" in str(err)
    else:
        raise AssertionError("expected ValueError for another format version")
