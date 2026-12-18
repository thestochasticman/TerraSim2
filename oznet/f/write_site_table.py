import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np

from oznet.f.load_station_series import load_station_series
from oznet.k.station import Station

OZNET_SITES_CSV = Path(__file__).resolve().parents[2] / "data" / "oznet_sites.csv"
COLUMNS = ("stub", "site", "west", "south", "east", "north", "start", "end", "centre_lat", "centre_lon", "stations", "notes")


def write_site_table(root: Path, path: Path = OZNET_SITES_CSV, half_width: float = 0.005) -> list[dict]:
    """Write a model site per OzNet station: a small window about it for the span of its record.

    Usage:
        python -m oznet.f.write_site_table [--root <folder> | $OZNET_DIR] [--out data/oznet_sites.csv] [--half-width 0.005]

    The stations are kilometres apart and the model runs on 10 m cells,
    so each station gets its own window, wide enough to take in the
    slope above it. The table has ``data/dense_sites.csv``'s columns, so
    the same ingest reads it. A station's site runs from the first to
    the last day with a calibrated soil moisture reading; a station with
    no prepared series or no such reading is left out.

    Parameters
    ----------
    root : Path
        The archive's folder, holding ``stations.json``
        (``download_stations``) and ``daily/`` (``prepare_daily_series``).
    path : Path
        The table written.
    half_width : float, degrees
        Half the window's side in latitude and in longitude; 0.005 is
        about 1.1 km north to south and 0.9 km east to west at 35 S.

    Returns
    -------
    list of dict
        The rows written, in the order of ``stations.json``.
    """
    root = Path(root)
    stations = [Station.from_dict(entry) for entry in json.loads((root / "stations.json").read_text())["stations"]]
    rows = []
    for station in stations:
        folder = root / "daily" / station.code.lower()
        if not (folder / "manifest.json").exists():
            continue
        series = load_station_series(folder)
        sensors = series.select_sensors("soil_moisture")
        seen = np.isfinite(series.values[sensors]).any(axis=0) if sensors else np.zeros(series.n_days, dtype=bool)
        if not seen.any():
            continue
        days = series.dates[seen]
        depths = ", ".join(f"{series.sensors[i].depth_top:g}-{series.sensors[i].depth_bottom:g}" for i in sensors)
        rows.append(
            {
                "stub": f"oznet_{station.code.lower()}",
                "site": f"OzNet {station.code}",
                "west": f"{station.longitude - half_width:.6f}",
                "south": f"{station.latitude - half_width:.6f}",
                "east": f"{station.longitude + half_width:.6f}",
                "north": f"{station.latitude + half_width:.6f}",
                "start": str(days[0]),
                "end": str(days[-1]),
                "centre_lat": f"{station.latitude:.6f}",
                "centre_lon": f"{station.longitude:.6f}",
                "stations": f"1 station; soil moisture at {depths} m",
                "notes": f"{station.site} catchment; window of {half_width:g} degrees about the station",
            }
        )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def t():
    """Two stations with series become two rows about their positions for the span of their readings; a station
    without a series, and one with only raw probe periods, are left out."""
    import tempfile

    from oznet.f.write_station_series import write_station_series
    from oznet.k.sensor import Sensor
    from oznet.k.station_series import StationSeries

    root = Path(tempfile.mkdtemp())
    stations = [Station("Y2", -34.6548, 146.1103, 130.0, ""), Station("K5", -35.42, 147.60, 300.0, ""), Station("A1", -35.50, 148.10, 772.0, ""), Station("M1", -36.29, 148.97, 937.0, "")]
    (root / "stations.json").write_text(json.dumps({"stations": [s.to_dict() for s in stations]}))
    days = ["2004-01-01", "2004-01-02", "2004-01-03", "2004-01-04"]
    probes = [Sensor("soil_moisture", 0.0, 0.05, "%vol"), Sensor("soil_moisture", 0.0, 0.3, "%vol"), Sensor("suction", 0.125, 0.175, "kPa")]
    nan = np.nan
    write_station_series(StationSeries("Y2", days, probes, [[nan, 10.0, 11.0, nan], [nan, nan, 20.0, nan], [5.0, 5.0, 5.0, 5.0]], np.ones((3, 4), dtype=int)), root / "daily" / "y2")
    write_station_series(StationSeries("K5", days, [Sensor("soil_moisture", 0.015, 0.065, "mSec")], [[1.0, 1.0, 1.0, 1.0]], np.ones((1, 4), dtype=int)), root / "daily" / "k5")
    write_station_series(StationSeries("M1", days, probes[1:2], [[30.0, nan, nan, 31.0]], np.ones((1, 4), dtype=int)), root / "daily" / "m1")
    path = root / "sites.csv"
    rows = write_site_table(root, path, half_width=0.01)
    assert [r["stub"] for r in rows] == ["oznet_y2", "oznet_m1"]
    assert (rows[0]["start"], rows[0]["end"]) == ("2004-01-02", "2004-01-03"), "suction alone does not open the record"
    assert (rows[0]["west"], rows[0]["south"], rows[0]["east"], rows[0]["north"]) == ("146.100300", "-34.664800", "146.120300", "-34.644800")
    assert rows[0]["stations"] == "1 station; soil moisture at 0-0.05, 0-0.3 m" and rows[0]["notes"].startswith("yanco catchment")
    with open(path, newline="") as f:
        assert list(csv.DictReader(f)) == rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Write a model site per OzNet station.")
    parser.add_argument("--root", type=Path, default=None, help="the archive's folder; $OZNET_DIR by default")
    parser.add_argument("--out", type=Path, default=OZNET_SITES_CSV)
    parser.add_argument("--half-width", type=float, default=0.005, help="degrees")
    args = parser.parse_args()
    written = write_site_table(args.root or Path(os.environ["OZNET_DIR"]), args.out, args.half_width)
    print(f"{len(written)} sites written to {args.out}")
