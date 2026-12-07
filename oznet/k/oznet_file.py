import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

# What the archive's URLs share: everything before the site folder.
URL_ROOT = "/data/processed/webData/"
CORE_STATION = re.compile(r"[AKMY]\d+")
SELECTIONS = ("core", "tower", "all")


@dataclass(frozen=True)
class OznetFile:
    """One file of the OzNet archive, as its manifest lists it.

    Attributes
    ----------
    site : str
        The catchment group, upper case: ``"YANCO"``, ``"KYEAMBA"``,
        ``"ADELONG"``, ``"MURRUMBIDGEE"`` or ``"JAXA"`` (a flux tower).
    station : str
        The station's code as the manifest spells it, for example ``"K10"``.
    year : int, dimensionless
        The calendar year the file's season is filed under.
    period : str
        The season, ``"SU"``, ``"AU"``, ``"WI"`` or ``"SP"``; a few files
        carry other labels.
    url : str
        Where the file is served.
    """

    site: str
    station: str
    year: int
    period: str
    url: str

    def __post_init__(self):
        if not self.site or not self.station:
            raise ValueError("a file needs a site and a station")
        if not self.url.startswith(("http://", "https://")):
            raise ValueError(f"url must be absolute, got {self.url!r}")

    @property
    def is_core(self) -> bool:
        """Whether the file belongs to one of the 38 core stations: a letter and a number (``Y1``, ``K10``).

        The core stations are the ones with a page giving their
        coordinates. The dense Yanco focus-grid stations (``YA*``, ``YB*``)
        and the JAXA tower's instrument groups have none.
        """
        return self.site != "JAXA" and CORE_STATION.fullmatch(self.station.upper()) is not None

    @property
    def is_tower(self) -> bool:
        """Whether the file belongs to the JAXA flux tower at Yanco: fluxes, radiation and weather, half-yearly."""
        return self.site == "JAXA"

    def select(self, stations: str) -> bool:
        """Whether the file is in a named selection: ``"core"``, ``"tower"`` or ``"all"``."""
        if stations not in SELECTIONS:
            raise ValueError(f"stations must be one of {SELECTIONS}, got {stations!r}")
        return stations == "all" or (self.is_core if stations == "core" else self.is_tower)

    def get_local_path(self, root: Path) -> Path:
        """Where the file is kept under a local root: the URL's path below the archive's data folder.

        ``.../webData/yanco/y1/y1_25_su.xls`` goes to ``{root}/yanco/y1/y1_25_su.xls``,
        so the local tree mirrors the archive.
        """
        path = urlparse(self.url).path
        tail = path.split(URL_ROOT, 1)[1] if URL_ROOT in path else path.lstrip("/")
        return Path(root) / tail


def t():
    """A core station is told from a focus-grid one and from the tower; the local path mirrors the URL below webData."""
    f = OznetFile("YANCO", "Y1", 2025, "SU", "https://www.oznet.org.au/data/processed/webData/yanco/y1/y1_25_su.xls")
    assert f.is_core and f.get_local_path(Path("/d/oznet")) == Path("/d/oznet/yanco/y1/y1_25_su.xls")
    assert OznetFile("KYEAMBA", "k10", 2010, "WI", "https://x/data/processed/webData/kyeamba/k10/k10_10_wi.xls").is_core
    assert not OznetFile("YANCO", "YA4b", 2016, "SU", "https://x/data/processed/webData/yanco/YA4b/ya4b_16_su_sm.xls").is_core
    tower = OznetFile("JAXA", "WIND", 2010, "07", "https://x/data/processed/webData/jaxa/wind/w.xls")
    assert not tower.is_core and tower.is_tower and not f.is_tower
    assert (f.select("core"), f.select("tower"), f.select("all")) == (True, False, True) and (tower.select("core"), tower.select("tower"), tower.select("all")) == (False, True, True)
    try:
        f.select("some")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for an unknown selection")
    assert OznetFile("ADELONG", "A1", 2010, "SU", "https://x/elsewhere/a1.xls").get_local_path(Path("/d")) == Path("/d/elsewhere/a1.xls")
    for bad in (dict(site=""), dict(station=""), dict(url="/relative.xls")):
        try:
            OznetFile(**{"site": "YANCO", "station": "Y1", "year": 2025, "period": "SU", "url": "https://x/y.xls", **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
