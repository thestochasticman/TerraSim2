from pathlib import Path

import numpy as np

from oznet.f.compute_daily_means import compute_daily_means
from oznet.f.read_workbook import read_workbook
from oznet.k.sensor import Sensor
from oznet.k.station import SITE_OF_LETTER
from oznet.k.station_series import StationSeries

# Soil moisture is a percentage by volume: anything outside this is a logging fault, not a reading.
SOIL_MOISTURE_RANGE = (0.0, 100.0)


def read_station_series(root: Path, code: str, variables: tuple[str, ...] = ("soil_moisture", "suction")) -> StationSeries:
    """A station's whole record from its workbooks, as daily means per sensor.

    Every ``.xls`` in the station's folder with a sub-daily data sheet is
    read (``read_workbook``) and averaged by day (``compute_daily_means``);
    files without one, the eddy-covariance ones, are skipped. A sensor is
    a variable over a depth interval in given units, so a probe that was
    moved or re-labelled becomes a new sensor and the old one's record
    simply ends. Calibrated soil moisture outside 0 to 100 %vol is
    treated as missing. Where two files cover the same day, their
    readings are pooled.

    Parameters
    ----------
    root : Path
        The archive's folder, holding ``<site>/<station>/``.
    code : str
        The station, any case.
    variables : tuple of str
        Which of ``Sensor``'s variables to keep.

    Returns
    -------
    StationSeries
        From the first to the last day read, sensors ordered by variable
        then depth. ``counts`` are the sub-daily readings per day.
    """
    code = code.upper()
    folder = Path(root) / SITE_OF_LETTER[code[0]] / code.lower()
    paths = sorted(folder.glob("*.xls")) + sorted(folder.glob("*.XLS"))
    if not paths:
        raise FileNotFoundError(f"no workbooks for {code} in {folder}")
    parts = []
    for path in paths:
        try:
            book = read_workbook(path)
        except (ValueError, IndexError):
            continue
        keep = [i for i, sensor in enumerate(book["sensors"]) if sensor.variable in variables]
        values = book["values"][keep]
        for row, i in enumerate(keep):
            if book["sensors"][i].is_calibrated:
                low, high = SOIL_MOISTURE_RANGE
                values[row, (values[row] < low) | (values[row] > high)] = np.nan
        dates, means, counts = compute_daily_means(book["times"], values)
        parts.append(([book["sensors"][i] for i in keep], dates, np.nan_to_num(means) * counts, counts))
    parts = [part for part in parts if part[1].size]
    if not parts:
        raise ValueError(f"no workbook of {code} holds any of {variables}")
    sensors = sorted({sensor for part in parts for sensor in part[0]}, key=lambda s: (s.variable, s.depth_top or 0.0, s.depth_bottom or 0.0, s.units))
    first = min(part[1][0] for part in parts)
    last = max(part[1][-1] for part in parts)
    n_days = int((last - first).astype(np.int64)) + 1
    sums = np.zeros((len(sensors), n_days))
    counts = np.zeros((len(sensors), n_days), dtype=np.int64)
    for part_sensors, dates, part_sums, part_counts in parts:
        offset = int((dates[0] - first).astype(np.int64))
        for row, sensor in enumerate(part_sensors):
            target = sensors.index(sensor)
            sums[target, offset : offset + dates.size] += part_sums[row]
            counts[target, offset : offset + dates.size] += part_counts[row]
    with np.errstate(divide="ignore", invalid="ignore"):
        values = np.where(counts > 0, sums / counts, np.nan)
    return StationSeries(code, first + np.arange(n_days), sensors, values, counts)


def t():
    """K10's record: years of days without gaps, its three main probes present, contents within range, and a day's
    mean equal to the mean of that day's readings in its workbook. Skipped when the archive is not on this machine."""
    import os
    from unittest import SkipTest

    root = Path(os.environ.get("OZNET_DIR", "/g/data/xe2/ya6227/data/oznet"))
    if not (root / "kyeamba" / "k10").exists():
        raise SkipTest(f"no OzNet archive at {root}")
    series = read_station_series(root, "k10")
    assert series.code == "K10" and series.n_days > 365 * 10
    moisture = series.select_sensors("soil_moisture")
    assert Sensor("soil_moisture", 0.0, 0.3, "%vol") in [series.sensors[i] for i in moisture] and len(moisture) >= 3
    held = series.values[moisture]
    assert np.nanmin(held) >= 0.0 and np.nanmax(held) <= 100.0 and np.isfinite(held).sum() > 1000
    assert all(sensor.variable in ("soil_moisture", "suction") for sensor in series.sensors)
    path = sorted((root / "kyeamba" / "k10").glob("*_sm.xls"))[10]
    book = read_workbook(path)
    row = book["sensors"].index(Sensor("soil_moisture", 0.0, 0.3, "%vol"))
    dates, means, counts = compute_daily_means(book["times"], book["values"][[row]])
    day = int(np.flatnonzero(counts[0] > 10)[3])
    at = int((dates[day] - series.dates[0]).astype(np.int64))
    target = series.sensors.index(Sensor("soil_moisture", 0.0, 0.3, "%vol"))
    assert abs(series.values[target, at] - means[0, day]) < 1e-9 and series.counts[target, at] == counts[0, day]
    try:
        read_station_series(root, "K9")
    except FileNotFoundError as err:
        assert "K9" in str(err)
    else:
        raise AssertionError("expected FileNotFoundError for a station that does not exist")
