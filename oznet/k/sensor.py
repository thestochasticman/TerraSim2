from dataclasses import dataclass

VARIABLES = ("soil_moisture", "suction", "temperature", "rainfall")


@dataclass(frozen=True)
class Sensor:
    """What one column of an OzNet workbook measures, and over what depth.

    A station's columns change over its life: probes were moved,
    replaced and re-labelled. Two columns are the same sensor when
    these four fields agree.

    Attributes
    ----------
    variable : str
        One of ``VARIABLES``.
    depth_top, depth_bottom : float or None, m
        The depth interval sensed, ``0 <= depth_top < depth_bottom``;
        both None for rainfall.
    units : str
        As the workbook states them, without brackets: ``"%vol"`` for a
        calibrated soil moisture, ``"mSec"`` for a probe's raw period,
        ``"kPa"``, ``"C"``, ``"mm"``.
    """

    variable: str
    depth_top: float | None
    depth_bottom: float | None
    units: str

    def __post_init__(self):
        if self.variable not in VARIABLES:
            raise ValueError(f"variable must be one of {VARIABLES}, got {self.variable!r}")
        if self.variable == "rainfall":
            if self.depth_top is not None or self.depth_bottom is not None:
                raise ValueError("rainfall has no depth")
        elif self.depth_top is None or self.depth_bottom is None or not 0 <= self.depth_top < self.depth_bottom:
            raise ValueError(f"depths must satisfy 0 <= depth_top < depth_bottom, got {self.depth_top}, {self.depth_bottom}")

    @property
    def is_calibrated(self) -> bool:
        """Whether a soil moisture column is a volumetric content, not a probe's raw signal."""
        return self.variable == "soil_moisture" and self.units == "%vol"

    def to_dict(self) -> dict:
        """The sensor as plain JSON values."""
        return {"variable": self.variable, "depth_top": self.depth_top, "depth_bottom": self.depth_bottom, "units": self.units}

    @classmethod
    def from_dict(cls, data: dict) -> "Sensor":
        """The sensor ``to_dict`` wrote."""
        return cls(data["variable"], data["depth_top"], data["depth_bottom"], data["units"])


def t():
    """Holds its fields, compares by them, knows a calibrated content from a raw period, and refuses bad variables and depths."""
    probe = Sensor("soil_moisture", 0.0, 0.3, "%vol")
    assert probe == Sensor("soil_moisture", 0.0, 0.3, "%vol") and probe != Sensor("soil_moisture", 0.3, 0.6, "%vol")
    assert probe.is_calibrated and not Sensor("soil_moisture", 0.015, 0.065, "mSec").is_calibrated and not Sensor("suction", 0.125, 0.175, "kPa").is_calibrated
    assert Sensor.from_dict(probe.to_dict()) == probe and Sensor("rainfall", None, None, "mm").depth_top is None
    assert len({probe, Sensor("soil_moisture", 0.0, 0.3, "%vol")}) == 1, "usable as a key"
    for bad in (("moisture", 0.0, 0.3, "%vol"), ("soil_moisture", 0.3, 0.3, "%vol"), ("soil_moisture", None, 0.3, "%vol"), ("rainfall", 0.0, 0.1, "mm")):
        try:
            Sensor(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
