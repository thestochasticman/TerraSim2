import argparse
import os
from pathlib import Path

from oznet.f.download_stations import CORE_STATIONS
from oznet.f.read_station_series import read_station_series
from oznet.f.write_station_series import write_station_series


def prepare_daily_series(root: Path, codes: tuple[str, ...] = CORE_STATIONS) -> dict[str, Path]:
    """Turn each station's workbooks into its daily series on disk.

    Usage:
        python -m oznet.f.prepare_daily_series [--root <folder> | $OZNET_DIR] [stations ...]

    Each station is read whole (``read_station_series``: soil moisture
    and suction) and written to ``{root}/daily/<code>/``
    (``write_station_series``), replacing what was there. A station that
    cannot be read is reported and left out. The whole archive takes a
    few minutes.

    Parameters
    ----------
    root : Path
        The archive's folder.
    codes : tuple of str
        The stations to prepare.

    Returns
    -------
    dict of str to Path
        The folder written per station.
    """
    written = {}
    for code in codes:
        try:
            series = read_station_series(root, code)
        except (FileNotFoundError, ValueError) as err:
            print(f"{code}: skipped ({err})")
            continue
        written[code.upper()] = write_station_series(series, Path(root) / "daily" / code.lower())
        print(f"{code.upper()}: {series.dates[0]} to {series.dates[-1]}, {series.n_sensors} sensors")
    return written


def t():
    """One station of the real archive is written where the others will be and reads back; a station without
    workbooks is skipped. Skipped when the archive is not on this machine."""
    import shutil
    import tempfile
    from unittest import SkipTest

    from oznet.f.load_station_series import load_station_series

    archive = Path(os.environ.get("OZNET_DIR", "/g/data/xe2/ya6227/data/oznet"))
    if not (archive / "adelong" / "a2").exists():
        raise SkipTest(f"no OzNet archive at {archive}")
    root = Path(tempfile.mkdtemp())
    shutil.copytree(archive / "adelong" / "a2", root / "adelong" / "a2")
    written = prepare_daily_series(root, ("A2", "A9"))
    assert list(written) == ["A2"] and written["A2"] == root / "daily" / "a2"
    series = load_station_series(written["A2"])
    assert series.code == "A2" and str(series.dates[0]) == "2001-11-30" and len(series.select_sensors("soil_moisture")) >= 4


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare the OzNet stations' daily series from their workbooks.")
    parser.add_argument("stations", nargs="*", help="station codes; the 38 core stations by default")
    parser.add_argument("--root", type=Path, default=None, help="the archive's folder; $OZNET_DIR by default")
    args = parser.parse_args()
    done = prepare_daily_series(args.root or Path(os.environ["OZNET_DIR"]), tuple(args.stations) or CORE_STATIONS)
    print(f"{len(done)} stations prepared")
