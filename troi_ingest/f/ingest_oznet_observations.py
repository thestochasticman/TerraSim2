import os
from pathlib import Path

import numpy as np

from oznet.f.load_station_series import load_station_series
from oznet.f.write_site_table import OZNET_SITES_CSV
from terrasim2.k.site_observations import SiteObservations
from troi_ingest.f.compute_window import compute_window
from troi_ingest.f.locate_points_on_window import locate_points_on_window
from troi_ingest.f.read_dense_sites import read_dense_sites

OZNET_ROOT = Path(os.environ.get("OZNET_DIR", "/g/data/xe2/ya6227/data/oznet"))


def ingest_oznet_observations(stub: str, root: Path = OZNET_ROOT, table: Path = OZNET_SITES_CSV, min_readings: int = 1) -> SiteObservations:
    """An OzNet station's daily soil moisture as the observations of its site.

    The site's window comes from the table (``oznet.f.write_site_table``)
    and the station sits at the window's middle, where the row's centre
    is. Each calibrated soil moisture sensor gives one observation per
    day it has a mean: the content as a fraction over the sensor's depth
    interval, with the count of readings behind it. Raw probe periods and
    suction are left out.

    Parameters
    ----------
    stub : str
        ``oznet_<code>``, a row of the table.
    root : Path
        The archive's folder, holding ``daily/<code>/``
        (``oznet.f.prepare_daily_series``).
    table : Path
        The OzNet site table.
    min_readings : int, dimensionless
        Fewest readings a day's mean needs to be kept.

    Returns
    -------
    SiteObservations
        One station, named by its code. ``meta`` records the stub, the
        source folder and the sensors' depths.
    """
    sites = {s["stub"]: s for s in read_dense_sites(table)}
    if stub not in sites:
        raise KeyError(f"no site {stub!r} in {Path(table).name}")
    site = sites[stub]
    code = stub.removeprefix("oznet_")
    series = load_station_series(Path(root) / "daily" / code)
    west, south, east, north = site["bbox"]
    row, col, inside = locate_points_on_window(np.array([(west + east) / 2]), np.array([(south + north) / 2]), site["bbox"])
    if not inside[0]:
        raise ValueError(f"{stub}: the station does not fall in its own window")
    row0, row1, col0, col1 = compute_window(site["bbox"])
    in_dates = (series.dates >= np.datetime64(site["start"])) & (series.dates <= np.datetime64(site["end"]))
    columns = {name: [] for name in ("dates", "top", "bottom", "vwc", "n")}
    sensors = series.select_sensors("soil_moisture")
    for i in sensors:
        sensor = series.sensors[i]
        content = series.values[i] / 100.0
        keep = in_dates & np.isfinite(content) & (series.counts[i] >= min_readings)
        columns["dates"].append(series.dates[keep])
        columns["top"].append(np.full(keep.sum(), sensor.depth_top))
        columns["bottom"].append(np.full(keep.sum(), sensor.depth_bottom))
        columns["vwc"].append(content[keep])
        columns["n"].append(series.counts[i][keep])
    if not sensors or not sum(len(d) for d in columns["dates"]):
        raise ValueError(f"{stub}: no calibrated soil moisture in {root}")
    dates, top, bottom, vwc, n = (np.concatenate(columns[name]) for name in ("dates", "top", "bottom", "vwc", "n"))
    order = np.lexsort((top, dates))
    count = order.size
    meta = {
        "stub": stub,
        "source": str(Path(root) / "daily" / code),
        "network": "OzNet",
        "sensors": [[series.sensors[i].depth_top, series.sensors[i].depth_bottom] for i in sensors],
        "n_readings": int(n.sum()),
    }
    return SiteObservations(
        shape=(row1 - row0, col1 - col0),
        dates=dates[order],
        row=np.full(count, row[0]),
        col=np.full(count, col[0]),
        station=np.zeros(count, dtype=int),
        stations=[series.code],
        depth_top=top[order],
        depth_bottom=bottom[order],
        vwc=vwc[order],
        n=n[order],
        meta=meta,
    )


def t1():
    """A made-up station: percent becomes a fraction, NaN days and thin days drop, the raw probe and suction are
    left out, the station lands mid-window, and days outside the site's span are cut."""
    import tempfile

    from oznet.f.write_station_series import write_station_series
    from oznet.k.sensor import Sensor
    from oznet.k.station_series import StationSeries

    root = Path(tempfile.mkdtemp())
    days = ["2004-01-01", "2004-01-02", "2004-01-03", "2004-01-04"]
    probes = [Sensor("soil_moisture", 0.0, 0.3, "%vol"), Sensor("soil_moisture", 0.0, 0.05, "%vol"), Sensor("soil_moisture", 0.015, 0.065, "mSec"), Sensor("suction", 0.125, 0.175, "kPa")]
    nan = np.nan
    values = [[30.0, 31.0, nan, 33.0], [10.0, 11.0, 12.0, 13.0], [1.0, 1.0, 1.0, 1.0], [5.0, 5.0, 5.0, 5.0]]
    counts = [[48, 48, 0, 48], [48, 2, 48, 48], [48, 48, 48, 48], [48, 48, 48, 48]]
    write_station_series(StationSeries("Y2", days, probes, values, counts), root / "daily" / "y2")
    table = root / "sites.csv"
    table.write_text("stub,site,west,south,east,north,start,end,notes\noznet_y2,OzNet Y2,146.1053,-34.6598,146.1153,-34.6498,2004-01-01,2004-01-03,\n")
    obs = ingest_oznet_observations("oznet_y2", root, table, min_readings=10)
    assert obs.stations == ["Y2"] and obs.n_points == 4
    assert [str(d) for d in obs.dates] == ["2004-01-01", "2004-01-01", "2004-01-02", "2004-01-03"]
    assert obs.depth_bottom.tolist() == [0.05, 0.3, 0.3, 0.05] and np.allclose(obs.vwc, [0.10, 0.30, 0.31, 0.12]) and obs.n.tolist() == [48, 48, 48, 48]
    rows, cols = obs.shape
    assert abs(obs.row[0] - rows / 2) <= 1 and abs(obs.col[0] - cols / 2) <= 1 and len(set(obs.row)) == 1
    assert sorted(obs.meta["sensors"]) == [[0.0, 0.05], [0.0, 0.3]]
    try:
        ingest_oznet_observations("oznet_y9", root, table)
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError for a stub not in the table")


def t2():
    """A real station on the committed table: every probe within 0.9 m, contents within 0 to 1."""
    from unittest import SkipTest

    if not (OZNET_ROOT / "daily" / "y2" / "manifest.json").exists():
        raise SkipTest(f"no prepared OzNet series at {OZNET_ROOT}")
    obs = ingest_oznet_observations("oznet_y2")
    layers = sorted({(float(a), float(b)) for a, b in zip(obs.depth_top, obs.depth_bottom)})
    assert (0.0, 0.3) in layers and (0.3, 0.6) in layers and (0.6, 0.9) in layers
    assert obs.n_points > 10000 and obs.vwc.min() >= 0 and obs.vwc.max() <= 1


def t():
    t1()
    t2()
