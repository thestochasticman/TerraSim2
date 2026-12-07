from gadi.k.environment_spec import EnvironmentSpec


def parse_environment_spec(text: str) -> EnvironmentSpec:
    """Read a conda environment file of the plain shape this repository's ``environment.yml`` has.

    Not a YAML parser, so that nothing beyond the standard library is
    needed before the environment exists: it reads ``name: value`` and
    the two block lists ``channels:`` and ``dependencies:``, one
    ``- item`` per line, and ignores comments and blank lines. A nested
    entry under ``dependencies`` (a ``- pip:`` block) is refused, since
    this route installs conda packages only.

    Parameters
    ----------
    text : str
        The file's contents.

    Returns
    -------
    EnvironmentSpec
    """
    name = ""
    lists: dict[str, list[str]] = {"channels": [], "dependencies": []}
    current = None
    for raw in text.splitlines():
        line = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        if not line.startswith((" ", "-")):
            key, _, value = line.partition(":")
            current = key.strip() if key.strip() in lists else None
            if key.strip() == "name":
                name = value.strip()
            continue
        item = line.strip()
        if current is None or not item.startswith("- "):
            raise ValueError(f"cannot read this line of the environment file: {raw!r}")
        item = item[2:].strip()
        if item.endswith(":"):
            raise ValueError(f"nested entries such as {item!r} are not supported; list conda packages only")
        lists[current].append(item)
    return EnvironmentSpec(name, [c for c in lists["channels"] if c != "nodefaults"], lists["dependencies"])


def t():
    """A small file gives its name, channels without nodefaults and packages, comments dropped; a pip block is
    refused; this repository's own environment.yml reads as borevitz_lab on conda-forge with Python and Node."""
    from pathlib import Path

    text = "# header\nname: lab\nchannels:\n  - conda-forge\n  - nodefaults\ndependencies:\n  - python=3.11\n  # the model\n  - zarr>=3  # stores\n\n  - nodejs=22\n"
    spec = parse_environment_spec(text)
    assert (spec.name, spec.channels, spec.packages) == ("lab", ("conda-forge",), ("python=3.11", "zarr>=3", "nodejs=22"))
    try:
        parse_environment_spec("name: lab\nchannels:\n  - conda-forge\ndependencies:\n  - pip\n  - pip:\n    - troi\n")
    except ValueError as err:
        assert "nested" in str(err)
    else:
        raise AssertionError("expected ValueError for a pip block")
    own = parse_environment_spec((Path(__file__).resolve().parents[2] / "environment.yml").read_text())
    assert own.name == "borevitz_lab" and own.channels == ("conda-forge",)
    assert "python=3.11" in own.packages and "nodejs=22" in own.packages and "fastapi" in own.packages and "zarr>=3" in own.packages
