from dataclasses import dataclass

# The catchment group each station code's letter belongs to, as the archive's folders are named.
SITE_OF_LETTER = {"A": "adelong", "K": "kyeamba", "M": "murrumbidgee", "Y": "yanco"}


@dataclass(frozen=True)
class Station:
    """One OzNet monitoring station: where it is.

    Attributes
    ----------
    code : str
        The station's code, upper case: ``"K1"``, ``"Y10"``.
    latitude : float, degrees
        North positive, so negative here.
    longitude : float, degrees
        East positive.
    elevation : float or None, m
        Above sea level as the station's page gives it; None when the
        page gives none.
    description : str
        What the station's page says about the place, possibly empty.
    """

    code: str
    latitude: float
    longitude: float
    elevation: float | None = None
    description: str = ""

    def __post_init__(self):
        if not self.code or self.code != self.code.upper() or self.code[0] not in SITE_OF_LETTER:
            raise ValueError(f"code must be upper case and start with one of {sorted(SITE_OF_LETTER)}, got {self.code!r}")
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError(f"latitude and longitude must be in degrees, got {self.latitude}, {self.longitude}")

    @property
    def site(self) -> str:
        """The catchment group's folder name: ``"kyeamba"`` for ``K1``."""
        return SITE_OF_LETTER[self.code[0]]

    def to_dict(self) -> dict:
        """The station as plain JSON values."""
        return {"code": self.code, "latitude": self.latitude, "longitude": self.longitude, "elevation": self.elevation, "description": self.description}

    @classmethod
    def from_dict(cls, data: dict) -> "Station":
        """The station ``to_dict`` wrote."""
        return cls(data["code"], data["latitude"], data["longitude"], data.get("elevation"), data.get("description", ""))


def t():
    """Holds its fields, names its site from its letter, round-trips through a dict, and refuses bad codes and coordinates."""
    k1 = Station("K1", -35.49322, 147.55912, 437.0, "steep slope")
    assert k1.site == "kyeamba" and Station("Y10", -34.9, 146.3).site == "yanco" and Station("Y10", -34.9, 146.3).elevation is None
    assert Station.from_dict(k1.to_dict()) == k1
    for bad in (dict(code="k1"), dict(code=""), dict(code="X1"), dict(latitude=-135.0), dict(longitude=347.0)):
        try:
            Station(**{**dict(code="K1", latitude=-35.5, longitude=147.6), **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
