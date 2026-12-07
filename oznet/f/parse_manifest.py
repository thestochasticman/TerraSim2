import json
import re

from oznet.k.oznet_file import OznetFile

HREF = re.compile(r"href='([^']+)'")


def parse_manifest(text: str) -> list[OznetFile]:
    """Every file the OzNet manifest lists.

    The manifest (``mdbdata/jsonData.json``) is ``{"data": [...]}``, each
    entry with ``site``, ``station``, ``year``, ``period`` and ``link``,
    the last an HTML anchor whose ``href`` is the file's URL.

    Parameters
    ----------
    text : str
        The manifest's JSON.

    Returns
    -------
    list of OznetFile
        In the manifest's order. An entry whose link holds no URL is refused.
    """
    files = []
    for entry in json.loads(text)["data"]:
        found = HREF.search(entry["link"])
        if found is None:
            raise ValueError(f"manifest entry has no file URL: {entry}")
        files.append(OznetFile(entry["site"].upper(), entry["station"], int(entry["year"]), entry["period"], found.group(1)))
    return files


def t():
    """Entries in the shape the server gave on 7 December 2026 become files with their URL pulled from the anchor;
    an entry without one is refused."""
    text = json.dumps(
        {
            "data": [
                {"link": "<a href='https://www.oznet.org.au/data/processed/webData/yanco/y1/y1_25_su.xls'>Download</a>", "period": "SU", "site": "YANCO", "station": "Y1", "year": "2025"},
                {"link": "<a href='https://www.oznet.org.au/data/processed/webData/yanco/YA4b/ya4b_16_su_sm.xls'>Download</a>", "period": "SU", "site": "Yanco", "station": "YA4b", "year": "2016"},
            ]
        }
    )
    first, second = parse_manifest(text)
    assert (first.site, first.station, first.year, first.period) == ("YANCO", "Y1", 2025, "SU") and first.url.endswith("/yanco/y1/y1_25_su.xls")
    assert second.site == "YANCO" and not second.is_core and first.is_core
    try:
        parse_manifest(json.dumps({"data": [{"link": "Download", "period": "SU", "site": "YANCO", "station": "Y1", "year": "2025"}]}))
    except ValueError as err:
        assert "no file URL" in str(err)
    else:
        raise AssertionError("expected ValueError for a link without a URL")
