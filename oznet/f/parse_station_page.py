import re

from oznet.k.station import Station

COORDINATES = re.compile(r"Latitude:\s*(-?\d+(?:\.\d+)?)\D{0,15}?Longitude:\s*(-?\d+(?:\.\d+)?)(?:.{0,25}?Elevation:\s*(\d+(?:\.\d+)?)\s*m)?", re.I | re.S)


def parse_station_page(code: str, html: str) -> Station:
    """A station from its page on the OzNet site.

    Each core station's page, ``https://www.oznet.org.au/<code>.html``,
    carries one line of the form ``Latitude: -35.49322, Longitude:
    147.55912 Elevation: 437m`` followed by a sentence or two about the
    place. Nothing else in the archive gives a station's position.

    Parameters
    ----------
    code : str
        The station's code, any case.
    html : str
        The page.

    Returns
    -------
    Station
        Its description is the text after the coordinates up to the
        page's link to the data; empty when the page leaves a placeholder.

    Raises
    ------
    ValueError
        When the page has no coordinates.
    """
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    match = COORDINATES.search(text)
    if match is None:
        raise ValueError(f"the page for {code} gives no latitude and longitude")
    latitude, longitude, elevation = match.groups()
    after = text[match.end() :]
    description = re.split(r"-->|To view soil moisture", after, maxsplit=1)[0].strip()
    description = "" if re.search(r"\.{4,}", description) or not description.strip(". ") else description
    return Station(code.upper(), float(latitude), float(longitude), None if elevation is None else float(elevation), description)


def t():
    """Reads the coordinates, the elevation when given and the description; a placeholder description is empty; a page without coordinates is refused."""
    page = "<html><p>Schematic</p><p>Latitude: -35.49322, Longitude: 147.55912<br>Elevation: 437m</p><p>This site is in the Upper Kyeamba\n catchment.</p> --> <p>To view soil moisture and rainfall records</p></html>"
    k1 = parse_station_page("k1", page)
    assert k1 == Station("K1", -35.49322, 147.55912, 437.0, "This site is in the Upper Kyeamba catchment.")
    bare = parse_station_page("M2", "Latitude: -35.3088, Longitude: 149.2000 This site is located ........... --> To view")
    assert bare.elevation is None and bare.description == "" and bare.longitude == 149.2
    try:
        parse_station_page("YA4", "<html>Not Found</html>")
    except ValueError as err:
        assert "YA4" in str(err)
    else:
        raise AssertionError("expected ValueError for a page without coordinates")
