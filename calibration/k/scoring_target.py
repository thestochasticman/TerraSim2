from dataclasses import dataclass


@dataclass(frozen=True)
class ScoringTarget:
    """What a site's runs are scored against: which observations, read by a model of which root depth.

    The model holds one store over its root depth, so a site's
    observations are compared with it either layer by layer as they are,
    or averaged over a set of layers that together span the root zone.

    Attributes
    ----------
    stub : str
        The site, as in ``data/dense_sites.csv``.
    root_depth : float, m
        The root depth the model is run at for this comparison. Positive.
    layers : tuple of (float, float), m
        The depth intervals ``(top, bottom)`` of the observations scored.
        Observations over any other interval are left out.
    average_layers : bool
        False scores every observation in ``layers`` on its own. True
        averages a station's readings over all of ``layers`` per day into
        one observation, and keeps only station-days that have every layer.
    """

    stub: str
    root_depth: float
    layers: tuple[tuple[float, float], ...]
    average_layers: bool = False

    def __post_init__(self):
        if not self.stub:
            raise ValueError("stub must not be empty")
        if not self.root_depth > 0:
            raise ValueError(f"root_depth must be positive, got {self.root_depth}")
        layers = tuple((float(top), float(bottom)) for top, bottom in self.layers)
        if not layers:
            raise ValueError("layers must name at least one depth interval")
        if any(top < 0 or bottom <= top for top, bottom in layers):
            raise ValueError(f"every layer must satisfy 0 <= top < bottom, got {layers}")
        if len(set(layers)) != len(layers):
            raise ValueError(f"layers must be distinct, got {layers}")
        object.__setattr__(self, "layers", layers)

    def to_dict(self) -> dict:
        """The target as plain JSON values."""
        return {"stub": self.stub, "root_depth": self.root_depth, "layers": [list(layer) for layer in self.layers], "average_layers": self.average_layers}

    @classmethod
    def from_dict(cls, data: dict) -> "ScoringTarget":
        """The target ``to_dict`` wrote."""
        return cls(data["stub"], data["root_depth"], tuple(tuple(layer) for layer in data["layers"]), data["average_layers"])


def t():
    """Holds its fields with layers as float pairs, round-trips through a dict, and refuses bad depths and layers."""
    target = ScoringTarget("mri", 0.3, [(0.05, 0.15), (0.15, 0.25)], average_layers=True)
    assert target.layers == ((0.05, 0.15), (0.15, 0.25)) and target.average_layers
    assert ScoringTarget.from_dict(target.to_dict()) == target
    assert ScoringTarget("tarrawarra", 0.3, ((0, 0.3),)).average_layers is False
    for bad in (dict(stub=""), dict(root_depth=0), dict(layers=()), dict(layers=((0.3, 0.3),)), dict(layers=((-0.1, 0.3),)), dict(layers=((0, 0.3), (0, 0.3)))):
        try:
            ScoringTarget(**{**dict(stub="x", root_depth=0.3, layers=((0, 0.3),)), **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
