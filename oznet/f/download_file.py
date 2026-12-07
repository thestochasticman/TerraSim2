import urllib.error
from collections.abc import Callable
from pathlib import Path

from oznet.f.fetch_url import fetch_url
from oznet.k.oznet_file import OznetFile


def download_file(file: OznetFile, root: Path, fetch: Callable[[str], bytes] = fetch_url) -> bool:
    """Fetch one archive file into the local tree unless it is already there.

    The body is written to a ``.part`` file beside the destination and
    renamed into place, so a download cut off midway never leaves a
    truncated file that looks complete: "there and not empty" is the
    whole test for having a file.

    The manifest spells a few file names with a capital the server does
    not have (nine Yanco files of autumn 2021 on 7 December 2026:
    ``Y7_21_au.xls`` listed, ``y7_21_au.xls`` served). A listed name that
    is not found is asked for once more in lower case; the file is kept
    under the listed name either way, so the manifest still finds it.

    Parameters
    ----------
    file : OznetFile
    root : Path
        The local tree's root; the file goes to ``file.get_local_path(root)``.
    fetch : callable
        ``url -> bytes``; the network by default.

    Returns
    -------
    bool
        True when the file was fetched now, False when it was already held.
    """
    destination = file.get_local_path(root)
    if destination.exists() and destination.stat().st_size > 0:
        return False
    try:
        body = fetch(file.url)
    except urllib.error.HTTPError as err:
        head, _, name = file.url.rpartition("/")
        if err.code != 404 or name == name.lower():
            raise
        body = fetch(f"{head}/{name.lower()}")
    if not body:
        raise OSError(f"{file.url} came back empty")
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_name(destination.name + ".part")
    part.write_bytes(body)
    part.replace(destination)
    return True


def t():
    """A file is fetched once into the mirrored path and not again; an empty body is refused and leaves nothing;
    an empty file on disk does not count as held."""
    import tempfile

    root = Path(tempfile.mkdtemp())
    file = OznetFile("YANCO", "Y1", 2025, "SU", "https://x/data/processed/webData/yanco/y1/y1_25_su.xls")
    asked = []

    def fetch(url):
        asked.append(url)
        return b"workbook"

    assert download_file(file, root, fetch) is True and (root / "yanco" / "y1" / "y1_25_su.xls").read_bytes() == b"workbook"
    assert download_file(file, root, fetch) is False and asked == [file.url]
    assert not list(root.rglob("*.part"))
    other = OznetFile("YANCO", "Y2", 2025, "SU", "https://x/data/processed/webData/yanco/y2/y2_25_su.xls")
    try:
        download_file(other, root, lambda url: b"")
    except OSError as err:
        assert "empty" in str(err)
    else:
        raise AssertionError("expected OSError for an empty body")
    assert not other.get_local_path(root).exists()
    other.get_local_path(root).parent.mkdir(parents=True)
    other.get_local_path(root).write_bytes(b"")
    assert download_file(other, root, fetch) is True, "an empty file is fetched again"
    capital = OznetFile("YANCO", "Y7", 2021, "AU", "https://x/data/processed/webData/yanco/y7/Y7_21_au.xls")
    tried = []

    def fetch_lower_only(url):
        tried.append(url)
        if url.endswith("/Y7_21_au.xls"):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return b"workbook"

    assert download_file(capital, root, fetch_lower_only) is True and tried[-1].endswith("/yanco/y7/y7_21_au.xls")
    assert (root / "yanco" / "y7" / "Y7_21_au.xls").read_bytes() == b"workbook", "kept under the listed name"
    lower = OznetFile("YANCO", "Y8", 2021, "AU", "https://x/data/processed/webData/yanco/y8/y8_21_au.xls")

    def fetch_missing(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", None, None)

    try:
        download_file(lower, root, fetch_missing)
    except urllib.error.HTTPError as err:
        assert err.code == 404
    else:
        raise AssertionError("a lower-case name that is missing stays missing")
