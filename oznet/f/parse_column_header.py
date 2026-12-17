import re

from oznet.k.sensor import Sensor

PREFIXES = {"SM": "soil_moisture", "Suction": "suction", "Temp": "temperature"}
HEADER = re.compile(r"(SM|Suction|Temp)\s*(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?\s*cm", re.I)

# A probe labelled by one depth senses about this much soil, centred on it (the workbooks' MetaData sheets).
POINT_LENGTH = 0.05


def parse_column_header(name: str, units: str) -> Sensor | None:
    """The sensor a column of an OzNet data sheet holds, from its header and units cells.

    Headers read ``SM 0-30cm``, ``Suction 15cm``, ``Temp 2.5cm`` or
    ``20min Rainfall``, with a few variants (``SM0-60cm``,
    ``Temp 45cm Y3``). A range is the depth interval sensed. A single
    depth is a probe's mean depth, taken to sense ``POINT_LENGTH`` of
    soil centred there and not above the surface.

    Parameters
    ----------
    name : str
        The header cell.
    units : str
        The cell below it, such as ``"(%vol)"`` or ``"mSec"``.

    Returns
    -------
    Sensor or None
        None for the date column, a blank column, or anything else that
        is not a measurement.
    """
    name, units = name.strip(), units.strip().strip("()")
    if re.fullmatch(r"\d+min Rainfall", name, re.I):
        return Sensor("rainfall", None, None, units)
    match = HEADER.match(name)
    if match is None:
        return None
    prefix, first, second = match.groups()
    variable = PREFIXES[prefix.capitalize() if prefix.upper() != "SM" else "SM"]
    if second is not None:
        top, bottom = float(first) / 100.0, float(second) / 100.0
    else:
        centre = float(first) / 100.0
        top, bottom = max(centre - POINT_LENGTH / 2, 0.0), centre + POINT_LENGTH / 2
    return Sensor(variable, round(top, 4), round(bottom, 4), units)


def t():
    """Every header form the archive uses, by hand: ranges, single depths, the variants, rainfall, and what is not a measurement."""
    assert parse_column_header("SM 0-30cm", "(%vol)") == Sensor("soil_moisture", 0.0, 0.3, "%vol")
    assert parse_column_header("SM0-60cm", "(%vol)") == Sensor("soil_moisture", 0.0, 0.6, "%vol")
    assert parse_column_header("SM 3.5-73.5cm", "(%vol)") == Sensor("soil_moisture", 0.035, 0.735, "%vol")
    assert parse_column_header("SM 15cm", "mSec") == Sensor("soil_moisture", 0.125, 0.175, "mSec")
    assert parse_column_header("Suction 62.5cm", "(kPa)") == Sensor("suction", 0.6, 0.65, "kPa")
    assert parse_column_header("Suction 43-73cm", "(kPa)") == Sensor("suction", 0.43, 0.73, "kPa")
    assert parse_column_header("Temp 2.5cm", "(C)") == Sensor("temperature", 0.0, 0.05, "C")
    assert parse_column_header("Temp 45cm Y3", "(C)") == Sensor("temperature", 0.425, 0.475, "C")
    assert parse_column_header("20min Rainfall", "(mm)") == Sensor("rainfall", None, None, "mm")
    assert parse_column_header("30min Rainfall", "(mm)") == parse_column_header("20min Rainfall", "(mm)")
    for name in ("DATE-TIME", "", "Kyeamba-Waitara", "Daily Rainfall"):
        assert parse_column_header(name, "") is None, name
