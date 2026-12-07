import numpy as np
import numpy.typing as npt

from oznet.k.sensor import Sensor


class StationSeries:
    """One OzNet station's record as daily values per sensor.

    Parameters
    ----------
    code : str
        The station's code, upper case.
    dates : array_like of datetime64[D]
        Consecutive days, length D.
    sensors : list of Sensor
        Length S, distinct.
    values : array_like (S, D)
        Each sensor's daily mean in the sensor's units, NaN where the
        day has none.
    counts : array_like (S, D) of int, dimensionless
        The sub-daily readings behind each mean.

    Attributes
    ----------
    code : str
    dates : ndarray (D,), datetime64[D]
    sensors : list of Sensor
    values : ndarray (S, D), float64
    counts : ndarray (S, D), int64
    n_days, n_sensors : int, dimensionless
    """

    FORMAT_VERSION = 1

    def __init__(self, code: str, dates: npt.ArrayLike, sensors: list[Sensor], values: npt.ArrayLike, counts: npt.ArrayLike):
        self.code = str(code)
        self.dates = np.asarray(dates, dtype="datetime64[D]")
        self.sensors = list(sensors)
        self.values = np.asarray(values, dtype=np.float64)
        self.counts = np.asarray(counts, dtype=np.int64)
        if self.dates.ndim != 1 or (self.dates.size > 1 and np.any(np.diff(self.dates).astype(np.int64) != 1)):
            raise ValueError("dates must be consecutive days")
        if len(set(self.sensors)) != len(self.sensors):
            raise ValueError("sensors must be distinct")
        expected = (len(self.sensors), self.dates.size)
        if self.values.shape != expected or self.counts.shape != expected:
            raise ValueError(f"values and counts must have shape {expected}, got {self.values.shape} and {self.counts.shape}")

    @property
    def n_days(self) -> int:
        return self.dates.size

    @property
    def n_sensors(self) -> int:
        return len(self.sensors)

    def select_sensors(self, variable: str, calibrated_only: bool = True) -> list[int]:
        """Indices of the sensors of one variable, shallowest first; soil moisture in raw probe units left out unless asked."""
        chosen = [i for i, sensor in enumerate(self.sensors) if sensor.variable == variable and (variable != "soil_moisture" or not calibrated_only or sensor.is_calibrated)]
        return sorted(chosen, key=lambda i: (self.sensors[i].depth_top or 0.0, self.sensors[i].depth_bottom or 0.0))


def t():
    """Holds its arrays, selects a variable's sensors shallowest first without the uncalibrated ones, and refuses gaps,
    repeated sensors and mismatched shapes."""
    deep, shallow, raw, block = Sensor("soil_moisture", 0.3, 0.6, "%vol"), Sensor("soil_moisture", 0.0, 0.3, "%vol"), Sensor("soil_moisture", 0.125, 0.175, "mSec"), Sensor("suction", 0.125, 0.175, "kPa")
    dates = ["2024-01-01", "2024-01-02"]
    series = StationSeries("K1", dates, [deep, shallow, raw, block], np.arange(8.0).reshape(4, 2), np.ones((4, 2)))
    assert series.n_days == 2 and series.n_sensors == 4 and series.counts.dtype == np.int64
    assert series.select_sensors("soil_moisture") == [1, 0] and series.select_sensors("soil_moisture", calibrated_only=False) == [1, 2, 0]
    assert series.select_sensors("suction") == [3] and series.select_sensors("rainfall") == []
    for bad in (
        dict(dates=["2024-01-01", "2024-01-03"]),
        dict(sensors=[deep, deep, raw, block]),
        dict(values=np.zeros((4, 3))),
    ):
        try:
            StationSeries(**{**dict(code="K1", dates=dates, sensors=[deep, shallow, raw, block], values=np.zeros((4, 2)), counts=np.ones((4, 2))), **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {list(bad)}")
