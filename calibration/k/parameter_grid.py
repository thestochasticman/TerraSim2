import itertools

from app.api.k.run_request import RunRequest

# What a grid may not vary: the site and how the run is stored are not model settings.
FIXED_FIELDS = ("stub", "write_every_days", "chunk_days", "record_fluxes")


class ParameterGrid:
    """The values to try for each setting of a run, and every combination of them.

    Settings are named as on ``RunRequest``, which is everything that
    decides a run, so a configuration is a dict a ``RunRequest`` can be
    made from.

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
            if name not in RunRequest.model_fields or name in FIXED_FIELDS:
                raise ValueError(f"{name!r} is not a model setting of RunRequest")
            candidates = tuple(candidates)
            if not candidates or len(set(candidates)) != len(candidates):
                raise ValueError(f"{name} needs at least one value and no repeats, got {candidates}")
            self.values[name] = candidates
        for configuration in self.list_configurations():
            RunRequest(stub="x", **configuration)

    @property
    def n_configurations(self) -> int:
        count = 1
        for candidates in self.values.values():
            count *= len(candidates)
        return count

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
    for bad in ({"leak": [0]}, {"stub": ["a"]}, {"aspect_strength": []}, {"aspect_strength": [1, 1]}, {"percolation_fraction": [2]}):
        try:
            ParameterGrid(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
