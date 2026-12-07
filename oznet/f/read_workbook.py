import re
from pathlib import Path

import numpy as np

from oznet.f.parse_column_header import parse_column_header
from oznet.k.sensor import Sensor

DATA_SHEET = re.compile(r"\d+min Data\s*")
EXCEL_EPOCH = np.datetime64("1899-12-30T00:00", "m")

# Readings at or below this are the archive's flag for missing (-99, -99.9).
MISSING_BELOW = -90.0


def read_workbook(path: Path) -> dict:
    """One OzNet workbook's sub-daily readings, as the sheet holds them.

    The readings are on the sheet named ``20min Data`` or ``30min Data``:
    a title row, a header row, a units row, then one row per time step
    with the time as an Excel serial date. Missing readings, flagged
    -99 or -99.9, come back as NaN; nothing else is changed.

    Parameters
    ----------
    path : Path
        A ``.xls`` file of the archive.

    Returns
    -------
    dict
        ``title`` (str, the sheet's first cell), ``times`` (ndarray (N,)
        of datetime64[m], the end of each averaging period, local
        standard time as the archive keeps it), ``sensors`` (list of
        Sensor, length S, in column order) and ``values`` (ndarray
        (S, N), each in its sensor's units, NaN where missing). Rows
        without a time are dropped.

    Raises
    ------
    ValueError
        When the workbook has no such sheet, as the eddy-covariance files
        do not, or the sheet has no header row.
    """
    import xlrd

    book = xlrd.open_workbook(str(path), on_demand=True)
    names = [name for name in book.sheet_names() if DATA_SHEET.fullmatch(name)]
    if not names:
        raise ValueError(f"{path} has no sub-daily data sheet among {book.sheet_names()}")
    sheet = book.sheet_by_name(names[0])
    if sheet.nrows < 3 or "date" not in str(sheet.cell_value(1, 0)).lower():
        raise ValueError(f"{path}: sheet {names[0]!r} has no header row")
    headers, units = sheet.row_values(1), sheet.row_values(2)
    serial = _read_numbers(sheet.col_values(0, 3))
    kept = np.isfinite(serial)
    times = EXCEL_EPOCH + np.round(serial[kept] * 1440.0).astype("timedelta64[m]")
    sensors: list[Sensor] = []
    columns = []
    for index in range(1, sheet.ncols):
        sensor = parse_column_header(str(headers[index]), str(units[index]))
        if sensor is None or sensor in sensors:
            continue
        column = _read_numbers(sheet.col_values(index, 3))[kept]
        column[column <= MISSING_BELOW] = np.nan
        sensors.append(sensor)
        columns.append(column)
    values = np.stack(columns) if columns else np.empty((0, times.size))
    return {"title": str(sheet.cell_value(0, 0)).strip(), "times": times, "sensors": sensors, "values": values}


def _read_numbers(cells: list) -> np.ndarray:
    """Cells as floats, NaN for anything that is not a number."""
    return np.array([cell if isinstance(cell, (int, float)) and not isinstance(cell, bool) else np.nan for cell in cells], dtype=np.float64)


def t():
    """A summer workbook of K1 reads as the survey of the archive saw it; a file without the sheet is refused.
    Skipped when the archive is not on this machine."""
    import os
    from unittest import SkipTest

    root = Path(os.environ.get("OZNET_DIR", "/g/data/xe2/ya6227/data/oznet"))
    path = root / "kyeamba" / "k1" / "k1_05_su_sm.xls"
    if not path.exists():
        raise SkipTest(f"no OzNet archive at {root}")
    book = read_workbook(path)
    assert book["title"].startswith("Kyeamba-Waitara") and book["times"].dtype == np.dtype("datetime64[m]")
    assert str(book["times"][0]) == "2005-12-01T00:00" and str(book["times"][1]) == "2005-12-01T00:30" and book["times"].size == 4320
    assert Sensor("soil_moisture", 0.0, 0.3, "%vol") in book["sensors"] and Sensor("suction", 0.125, 0.175, "kPa") in book["sensors"]
    assert len(book["sensors"]) == 13 and book["values"].shape == (13, 4320)
    row = book["sensors"].index(Sensor("soil_moisture", 0.0, 0.3, "%vol"))
    assert abs(book["values"][row, 0] - 8.42) < 1e-9 and np.nanmin(book["values"]) > MISSING_BELOW
    other = root / "kyeamba" / "k10" / "k10_05_su_ec.xls"
    if other.exists():
        try:
            read_workbook(other)
        except ValueError as err:
            assert "no sub-daily data sheet" in str(err)
        else:
            raise AssertionError("expected ValueError for an eddy-covariance file")
