import itertools

from app.api.k.run_request import RunRequest

# What a grid may not vary: the site and how the run is stored are not model settings.
FIXED_FIELDS = ("stub", "write_every_days", "chunk_days", "record_fluxes")

# Settings of the layered step that RunRequest does not carry, each with the check a value must pass.
LAYERED_FIELDS = {"root_scale": lambda value: value > 0, "evaporation_depth": lambda value: value >= 0, "redistribution_multiplier": lambda value: value >= 0}


class ParameterGrid:
    """The values to try for each setting of a run, and every combination of them.

    Settings are named as on ``RunRequest``, which is everything that
    decides a run, so a configuration is a dict a ``RunRequest`` can be
    made from. The layered step's own settings (``LAYERED_FIELDS``:
    ``root_scale`` and ``evaporation_depth``, m, and the dimensionless
    ``redistribution_multiplier``) may be varied too; ``split_configuration`` parts
    them from the request's.

    Parameters
    ----------
    values : dict of str to sequence
        The candidate values per ``RunRequest`` field, each non-empty and
        without repeats. Units as on ``RunRequest``.

    Attributes
    ----------
    values : dict of str to tuple
        As given, in the given order.
    n_configurations : int, dimensionless
        The product of the candidate counts.
    """

    def __init__(self, values: dict):
        self.values: dict[str, tuple] = {}
        for name, candidates in values.items():
            if (name not in RunRequest.model_fields and name not in LAYERED_FIELDS) or name in FIXED_FIELDS:
                raise ValueError(f"{name!r} is not a model setting of RunRequest or the layered step")
            candidates = tuple(candidates)
            if not candidates or len(set(candidates)) != len(candidates):
                raise ValueError(f"{name} needs at least one value and no repeats, got {candidates}")
            self.values[name] = candidates
        for configuration in self.list_configurations():
            request_settings, layered_settings = self.split_configuration(configuration)
            RunRequest(stub="x", **request_settings)
            for name, value in layered_settings.items():
                if not LAYERED_FIELDS[name](value):
                    raise ValueError(f"{name} does not accept {value}")

    @property
    def n_configurations(self) -> int:
        count = 1
        for candidates in self.values.values():
            count *= len(candidates)
        return count

    @staticmethod
    def split_configuration(configuration: dict) -> tuple[dict, dict]:
        """A configuration as (the settings a ``RunRequest`` takes, the layered step's own)."""
        request_settings = {name: value for name, value in configuration.items() if name not in LAYERED_FIELDS}
        layered_settings = {name: value for name, value in configuration.items() if name in LAYERED_FIELDS}
        return request_settings, layered_settings

    def list_configurations(self) -> list[dict]:
        """Every combination as a dict of setting to value, the last-named setting varying fastest."""
        names = list(self.values)
        return [dict(zip(names, combination)) for combination in itertools.product(*self.values.values())]


def t():
    """Lists the product in order, counts it, and refuses unknown settings, fixed fields, empty lists, repeats and invalid values."""
    grid = ParameterGrid({"aspect_strength": [0, 2], "percolation_fraction": (0, 0.01, 0.05)})
    assert grid.n_configurations == 6
    listed = grid.list_configurations()
    assert listed[0] == {"aspect_strength": 0, "percolation_fraction": 0} and listed[1] == {"aspect_strength": 0, "percolation_fraction": 0.01}
    assert listed[-1] == {"aspect_strength": 2, "percolation_fraction": 0.05} and len(listed) == 6
    assert ParameterGrid({}).list_configurations() == [{}], "no settings is the one configuration of defaults"
    layered = ParameterGrid({"aspect_strength": [0], "root_scale": [0.1, 0.3]})
    assert layered.n_configurations == 2
    assert ParameterGrid.split_configuration(layered.list_configurations()[1]) == ({"aspect_strength": 0}, {"root_scale": 0.3})
    for bad in ({"root_scale": [0]}, {"evaporation_depth": [-0.1]}, {"redistribution_multiplier": [-1]}, {"leak": [0]}, {"stub": ["a"]}, {"aspect_strength": []}, {"aspect_strength": [1, 1]}, {"percolation_fraction": [2]}):
        try:
            ParameterGrid(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
