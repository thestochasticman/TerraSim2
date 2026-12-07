import argparse
import json
import os
import time
from collections.abc import Callable
from pathlib import Path

from oznet.f.download_documents import download_documents
from oznet.f.download_files import WORKERS, download_files
from oznet.f.fetch_manifest import fetch_manifest
from oznet.f.fetch_url import fetch_url
from oznet.k.oznet_file import SELECTIONS

MANIFEST_NAME = "manifest.json"


def download_archive(root: Path, stations: str = "core", workers: int = WORKERS, fetch: Callable[[str], bytes] = fetch_url, report_every: int = 50) -> dict:
    """Bring the local copy of the OzNet archive up to what the server lists, and record what is held.

    Fetches the manifest, downloads every file of the selection not yet
    held into ``{root}/{site}/{station}/`` and the archive's reports into
    ``{root}/documentation/``, and writes ``{root}/manifest.json``: every
    file the server lists, with its site, station, year, period, URL and
    local path, and whether it is held, whatever the selection, so two
    runs with different selections leave one whole picture. Safe to run
    again after an interruption or a walltime kill: held files are skipped.

    Usage, from the repo root (needs the internet, so on Gadi a login node or a copyq job):
        python -m oznet.f.download_archive [--root <folder>] [--stations core|tower|all] [--workers 12]

    The root defaults to ``$OZNET_DIR``. At about 10 kB/s per connection the
    38 core stations' record of 2001 to 2025, some 4.5 GB, takes around ten hours.

    Parameters
    ----------
    root : Path
        The local tree's root. Created if missing.
    stations : str
        ``"core"`` for the 38 core stations, the ones with published
        coordinates; ``"tower"`` for the JAXA flux tower at Yanco;
        ``"all"`` for everything, the Yanco focus grid included.
    workers : int, dimensionless
        Connections open at once.
    fetch : callable
        ``url -> bytes``; the network by default.
    report_every : int, dimensionless
        Print progress after this many files; 0 for silence.

    Returns
    -------
    dict
        For the selection: ``n_files``, ``n_held``, ``n_failed`` and
        ``failures`` (``{url: error}``, documents included).
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    listed = fetch_manifest("all", fetch=fetch)
    files = [f for f in listed if f.select(stations)]
    failures = download_files(files, root, workers=workers, fetch=fetch, report_every=report_every)
    failures.update(download_documents(root, fetch))
    entries = []
    for file in listed:
        local = file.get_local_path(root)
        entries.append({"site": file.site, "station": file.station, "year": file.year, "period": file.period, "url": file.url, "path": local.relative_to(root).as_posix(), "held": local.exists() and local.stat().st_size > 0})
    held = sum(1 for f in files if (p := f.get_local_path(root)).exists() and p.stat().st_size > 0)
    summary = {"n_files": len(files), "n_held": held, "n_failed": len(failures), "failures": failures}
    record = {"written_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": "https://www.oznet.org.au", "n_listed": len(listed), "n_listed_held": sum(e["held"] for e in entries), "files": entries}
    part = root / (MANIFEST_NAME + ".part")
    part.write_text(json.dumps(record, indent=1) + "\n")
    part.replace(root / MANIFEST_NAME)
    return summary


def t():
    """With a canned server: the core file is fetched and the focus-grid one left, the manifest on disk records
    the file as held with its relative path, and a second run fetches the manifest alone."""
    import tempfile

    from oznet.f.fetch_manifest import MANIFEST_URL

    listing = json.dumps(
        {
            "data": [
                {"link": "<a href='https://x/data/processed/webData/kyeamba/k1/k1_10_wi.xls'>D</a>", "period": "WI", "site": "KYEAMBA", "station": "K1", "year": "2010"},
                {"link": "<a href='https://x/data/processed/webData/yanco/YA4b/ya4b_16_su_sm.xls'>D</a>", "period": "SU", "site": "YANCO", "station": "YA4b", "year": "2016"},
            ]
        }
    ).encode()
    asked = []

    def fetch(url):
        asked.append(url)
        return listing if url == MANIFEST_URL else b"workbook"

    root = Path(tempfile.mkdtemp()) / "oznet"
    summary = download_archive(root, fetch=fetch, report_every=0)
    assert summary == {"n_files": 1, "n_held": 1, "n_failed": 0, "failures": {}}
    assert (root / "kyeamba" / "k1" / "k1_10_wi.xls").read_bytes() == b"workbook" and not (root / "yanco").exists()
    record = json.loads((root / MANIFEST_NAME).read_text())
    assert record["files"][0] == {"site": "KYEAMBA", "station": "K1", "year": 2010, "period": "WI", "url": "https://x/data/processed/webData/kyeamba/k1/k1_10_wi.xls", "path": "kyeamba/k1/k1_10_wi.xls", "held": True}
    assert (record["n_listed"], record["n_listed_held"]) == (2, 1) and record["files"][1]["held"] is False, "the whole listing is recorded, held or not"
    assert len(list((root / "documentation").iterdir())) == 6, "the reports come with any selection"
    asked.clear()
    download_archive(root, fetch=fetch, report_every=0)
    assert asked == [MANIFEST_URL]
    assert download_archive(root, stations="tower", fetch=fetch, report_every=0)["n_files"] == 0
    assert download_archive(root, stations="all", fetch=fetch, report_every=0) == {"n_files": 2, "n_held": 2, "n_failed": 0, "failures": {}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download the OzNet archive, resuming what is already held.")
    parser.add_argument("--root", type=Path, default=os.environ.get("OZNET_DIR"), help="local folder for the archive; $OZNET_DIR by default")
    parser.add_argument("--stations", choices=SELECTIONS, default="core", help="core: the 38 stations with published coordinates; tower: the JAXA flux tower; all: everything")
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args()
    if not args.root:
        parser.error("no folder: pass --root or set OZNET_DIR")
    result = download_archive(Path(args.root), stations=args.stations, workers=args.workers)
    print(f"{result['n_held']}/{result['n_files']} {args.stations} files held under {args.root}; {result['n_failed']} failed this run")
    raise SystemExit(1 if result["n_failed"] else 0)
