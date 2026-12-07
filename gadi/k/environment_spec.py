from dataclasses import dataclass


@dataclass(frozen=True)
class EnvironmentSpec:
    """What a conda environment file asks for.

    Attributes
    ----------
    name : str
        The environment's name.
    channels : tuple of str
        The channels packages come from, in priority order. ``nodefaults``
        is not a channel and is left out.
    packages : tuple of str
        The conda package specifications, as written, for example
        ``"python=3.11"`` or ``"zarr>=3"``.
    """

    name: str
    channels: tuple[str, ...]
    packages: tuple[str, ...]

    def __post_init__(self):
        object.__setattr__(self, "channels", tuple(self.channels))
        object.__setattr__(self, "packages", tuple(self.packages))
        if not self.name:
            raise ValueError("an environment needs a name")
        if not self.channels:
            raise ValueError("an environment needs at least one channel")
        if not self.packages:
            raise ValueError("an environment needs at least one package")
        for entry in (*self.channels, *self.packages):
            if not entry or any(c.isspace() for c in entry):
                raise ValueError(f"channels and packages are single words, got {entry!r}")


def t():
    """Lists become tuples; an empty name, no channels, no packages and an entry with a space are refused."""
    spec = EnvironmentSpec("lab", ["conda-forge"], ["python=3.11", "zarr>=3"])
    assert spec.channels == ("conda-forge",) and spec.packages == ("python=3.11", "zarr>=3")
    for bad in (dict(name=""), dict(channels=[]), dict(packages=[]), dict(packages=["numpy 2"])):
        try:
            EnvironmentSpec(**{"name": "lab", "channels": ["conda-forge"], "packages": ["numpy"], **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
