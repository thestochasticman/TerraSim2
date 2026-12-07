import urllib.error
from collections.abc import Callable
from unittest import SkipTest

from oznet.f.fetch_url import fetch_url
from oznet.f.parse_manifest import parse_manifest
from oznet.k.oznet_file import OznetFile

MANIFEST_URL = "https://www.oznet.org.au/mdbdata/jsonData.json"


def fetch_manifest(stations: str = "core", fetch: Callable[[str], bytes] = fetch_url) -> list[OznetFile]:
    """The files the OzNet archive serves now.

    Parameters
    ----------
    stations : str
        ``"core"`` for the 38 core stations' files (``OznetFile.is_core``):
        the ones whose coordinates are published, so the ones that can be
        placed on a terrain; ``"tower"`` for the JAXA flux tower's;
        ``"all"`` for everything, the Yanco focus grid included.
    fetch : callable
        ``url -> bytes``; the network by default.

    Returns
    -------
    list of OznetFile
        In the manifest's order.
    """
    return [f for f in parse_manifest(fetch(MANIFEST_URL).decode("utf-8")) if f.select(stations)]


def t():
    """With a canned manifest the core filter drops the focus-grid station. Against the server, the core set is
    38 stations on four sites and smaller than the whole; skipped when the server cannot be reached."""
    import json

    canned = json.dumps(
        {
            "data": [
                {"link": "<a href='https://x/data/processed/webData/yanco/y1/y1_25_su.xls'>D</a>", "period": "SU", "site": "YANCO", "station": "Y1", "year": "2025"},
                {"link": "<a href='https://x/data/processed/webData/yanco/YA4b/ya4b_16_su_sm.xls'>D</a>", "period": "SU", "site": "YANCO", "station": "YA4b", "year": "2016"},
            ]
        }
    ).encode()
    assert [f.station for f in fetch_manifest(fetch=lambda url: canned)] == ["Y1"]
    assert [f.station for f in fetch_manifest("all", fetch=lambda url: canned)] == ["Y1", "YA4b"] and fetch_manifest("tower", fetch=lambda url: canned) == []
    try:
        everything = fetch_manifest("all")
    except (urllib.error.URLError, OSError) as err:
        raise SkipTest(f"OzNet server not reachable: {err}") from err
    core = [f for f in everything if f.is_core]
    assert len({f.station for f in core}) == 38 and {f.site for f in core} == {"YANCO", "KYEAMBA", "ADELONG", "MURRUMBIDGEE"}
    assert 1000 < len(core) < len(everything)
    tower = [f for f in everything if f.is_tower]
    assert 0 < len(tower) < 200 and not any(f.is_core for f in tower)
