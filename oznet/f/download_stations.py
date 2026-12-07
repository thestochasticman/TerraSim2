import json
import urllib.error
from collections.abc import Callable
from pathlib import Path

from oznet.f.fetch_url import fetch_url
from oznet.f.parse_station_page import parse_station_page
from oznet.k.station import Station

STATION_PAGE = "https://www.oznet.org.au/{code}.html"

# The 38 core stations: the ones with a page giving their coordinates. Kyeamba has no K9.
CORE_STATIONS = tuple([f"A{i}" for i in range(1, 6)] + [f"K{i}" for i in range(1, 15) if i != 9] + [f"M{i}" for i in range(1, 8)] + [f"Y{i}" for i in range(1, 14)])


def download_stations(root: Path, codes: tuple[str, ...] = CORE_STATIONS, fetch: Callable[[str], bytes] = fetch_url) -> list[Station]:
    """Read each station's position from its page and keep the table beside the archive.

    Usage:
        python -m oznet.f.download_stations [--root <folder> | $OZNET_DIR]

    Stations already in ``{root}/stations.json`` are not fetched again;
    a station whose page is missing or gives no coordinates is reported
    and left out, and the rest are still written.

    Parameters
    ----------
    root : Path
        The archive's folder.
    codes : tuple of str
        The stations wanted, upper case.
    fetch : callable
        ``url -> bytes``; the default goes to the server.

    Returns
    -------
    list of Station
        Those of ``codes`` now in the table, in the order of ``codes``.
    """
    path = Path(root) / "stations.json"
    held = {entry["code"]: Station.from_dict(entry) for entry in json.loads(path.read_text())["stations"]} if path.exists() else {}
    for code in codes:
        if code in held:
            continue
        try:
            held[code] = parse_station_page(code, fetch(STATION_PAGE.format(code=code.lower())).decode("utf-8", "replace"))
        except (urllib.error.HTTPError, ValueError) as err:
            print(f"{code}: no position ({err})")
    Path(root).mkdir(parents=True, exist_ok=True)
    ordered = sorted(held.values(), key=lambda station: (station.code[0], int(station.code[1:])))
    path.write_text(json.dumps({"source": STATION_PAGE, "stations": [station.to_dict() for station in ordered]}, indent=2) + "\n")
    return [held[code] for code in codes if code in held]


def t():
    """Fetches only what the table lacks, writes it sorted, skips a station without a page, and names the 38 core stations."""
    import tempfile

    assert len(CORE_STATIONS) == 38 and len(set(CORE_STATIONS)) == 38 and CORE_STATIONS[0] == "A1" and CORE_STATIONS[-1] == "Y13"
    asked = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        if url.endswith("/k2.html"):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        number = int(url.rsplit("/", 1)[1][1:].split(".")[0])
        return f"Latitude: -35.{number}, Longitude: 147.{number} Elevation: 400m A paddock.".encode()

    root = Path(tempfile.mkdtemp())
    first = download_stations(root, ("K10", "K1", "K2"), fetch)
    assert [s.code for s in first] == ["K10", "K1"] and first[1].latitude == -35.1 and len(asked) == 3
    written = json.loads((root / "stations.json").read_text())
    assert [entry["code"] for entry in written["stations"]] == ["K1", "K10"], "sorted by letter then number"
    again = download_stations(root, ("K1", "K10", "K3"), fetch)
    assert [s.code for s in again] == ["K1", "K10", "K3"] and len(asked) == 4, "only K3 was new"


if __name__ == "__main__":
    import argparse
    import os

    parser = argparse.ArgumentParser(description="Read the OzNet core stations' positions from their pages.")
    parser.add_argument("--root", type=Path, default=None, help="the archive's folder; $OZNET_DIR by default")
    args = parser.parse_args()
    folder = args.root or Path(os.environ["OZNET_DIR"])
    stations = download_stations(folder)
    print(f"{len(stations)} of {len(CORE_STATIONS)} stations in {folder / 'stations.json'}")
