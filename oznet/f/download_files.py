import urllib.error
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from oznet.f.download_file import download_file
from oznet.f.fetch_url import fetch_url
from oznet.k.oznet_file import OznetFile

# The OzNet server limits each connection to about 10 kB/s, not each client (measured in
# DownscalingMoistureModel, 2026: one stream 9.5 kB/s, eight together 76 kB/s), so the only way
# to finish in hours is several streams at once. Twelve is kept modest for a public research archive.
WORKERS = 12


def download_files(files: list[OznetFile], root: Path, workers: int = WORKERS, fetch: Callable[[str], bytes] = fetch_url, report_every: int = 50) -> dict[str, str]:
    """Fetch many archive files into the local tree, several at a time, skipping the ones already held.

    A file that fails does not stop the rest; it is reported and can be
    had by running again, since held files cost nothing the second time.

    Parameters
    ----------
    files : list of OznetFile
    root : Path
        The local tree's root.
    workers : int, dimensionless
        Connections open at once.
    fetch : callable
        ``url -> bytes``; the network by default.
    report_every : int, dimensionless
        Print progress after this many files; 0 for silence.

    Returns
    -------
    dict
        ``{url: error message}`` for the files that failed; empty when all are held.
    """
    failures: dict[str, str] = {}

    def fetch_one(file: OznetFile) -> tuple[OznetFile, str | None]:
        try:
            download_file(file, root, fetch)
        except (urllib.error.URLError, OSError) as err:
            return file, f"{type(err).__name__}: {err}"
        return file, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for done, (file, error) in enumerate(pool.map(fetch_one, files), 1):
            if error is not None:
                failures[file.url] = error
                if report_every:
                    print(f"FAILED {file.url}: {error}", flush=True)
            if report_every and (done % report_every == 0 or done == len(files)):
                print(f"[{done}/{len(files)}] {len(failures)} failed", flush=True)
    return failures


def t():
    """Every file lands, one failure is reported without stopping the others, and a second pass fetches only what
    is missing."""
    import tempfile

    root = Path(tempfile.mkdtemp())
    files = [OznetFile("YANCO", f"Y{i}", 2025, "SU", f"https://x/data/processed/webData/yanco/y{i}/y{i}_25_su.xls") for i in range(1, 8)]
    broken = {files[3].url}
    asked = []

    def fetch(url):
        asked.append(url)
        if url in broken:
            raise OSError("connection reset")
        return b"workbook"

    failures = download_files(files, root, workers=3, fetch=fetch, report_every=0)
    assert list(failures) == [files[3].url] and "connection reset" in failures[files[3].url]
    assert sum(f.get_local_path(root).exists() for f in files) == 6
    broken.clear()
    asked.clear()
    assert download_files(files, root, workers=3, fetch=fetch, report_every=0) == {} and asked == [files[3].url]
