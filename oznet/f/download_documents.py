import urllib.error
from collections.abc import Callable
from pathlib import Path

from oznet.f.fetch_url import fetch_url

SITE = "https://www.oznet.org.au/"
# What the archive's documentation page links, 7 December 2026, and the flux tower's variable table.
DOCUMENTS = (
    "documentation/Soil_Moisture_Meteorological_Observation_of_Murrumbidgee_Catchment.pdf",  # Young et al. 2008: the 38 sites, their soils, instruments and data
    "documentation/CS616_Calibration_of_Murrumbidgee_Network.pdf",  # Yeoh et al. 2008: sensor calibration, with clay and silt per site and depth
    "documentation/CS615_Calibration.pdf",  # Western et al. 2000: field calibration of the old sites' sensors
    "documentation/Soil_Moistures_Merlin_.pdf",  # Merlin et al. 2007: measurement in heterogeneous terrain
    "documentation/forcing_data_prep_crcch_wd_2003_01.pdf",  # Siriwardena et al. 2003: the catchment's climate data set
    "data/JAXA_Data_Table.xlsx",  # the tower's variables, units and instruments
)


def download_documents(root: Path, fetch: Callable[[str], bytes] = fetch_url) -> dict[str, str]:
    """Fetch the archive's reports and the tower's variable table into ``{root}/documentation/``, skipping held ones.

    Parameters
    ----------
    root : Path
        The local tree's root.
    fetch : callable
        ``url -> bytes``; the network by default.

    Returns
    -------
    dict
        ``{url: error message}`` for the documents that failed; empty when all are held.
    """
    folder = Path(root) / "documentation"
    folder.mkdir(parents=True, exist_ok=True)
    failures = {}
    for relative in DOCUMENTS:
        destination = folder / Path(relative).name
        if destination.exists() and destination.stat().st_size > 0:
            continue
        url = SITE + relative
        try:
            body = fetch(url)
            if not body:
                raise OSError("came back empty")
        except (urllib.error.URLError, OSError) as err:
            failures[url] = f"{type(err).__name__}: {err}"
            continue
        part = destination.with_name(destination.name + ".part")
        part.write_bytes(body)
        part.replace(destination)
    return failures


def t():
    """Each document lands once under documentation/, a failing one is reported and the rest still arrive, and a
    second pass asks only for what is missing."""
    import tempfile

    root = Path(tempfile.mkdtemp())
    asked = []
    broken = {SITE + DOCUMENTS[1]}

    def fetch(url):
        asked.append(url)
        if url in broken:
            raise OSError("reset")
        return b"%PDF"

    failures = download_documents(root, fetch)
    assert list(failures) == [SITE + DOCUMENTS[1]] and len(asked) == len(DOCUMENTS)
    assert sorted(p.name for p in (root / "documentation").iterdir()) == sorted(Path(d).name for d in DOCUMENTS if d != DOCUMENTS[1])
    broken.clear()
    asked.clear()
    assert download_documents(root, fetch) == {} and asked == [SITE + DOCUMENTS[1]]
