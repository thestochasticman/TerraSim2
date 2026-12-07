from pathlib import Path


def compute_storage_directive(paths: list[Path]) -> str:
    """The PBS ``storage`` value that mounts every file system the given paths are on.

    On Gadi a job sees ``/g/data/<project>`` and ``/scratch/<project>``
    only when its ``storage`` directive names them, as ``gdata/<project>``
    and ``scratch/<project>`` joined by ``+``. Home and the system
    directories are always there and add nothing.

    Parameters
    ----------
    paths : list of Path
        Absolute paths the job reads or writes.

    Returns
    -------
    str
        For example ``"gdata/xe2+scratch/xe2"``: each mount once, sorted.
        Empty when no path needs one.
    """
    mounts = set()
    for path in paths:
        parts = Path(path).parts
        if len(parts) >= 4 and parts[1:3] == ("g", "data"):
            mounts.add(f"gdata/{parts[3]}")
        elif len(parts) >= 3 and parts[1] == "scratch":
            mounts.add(f"scratch/{parts[2]}")
    return "+".join(sorted(mounts))


def t():
    """Paths on /g/data and /scratch name their project's mount once each; home and system paths add nothing."""
    paths = [Path("/g/data/xe2/u/repo"), Path("/g/data/xe2/u/conda/bin/conda"), Path("/scratch/xe2/u/jobs"), Path("/home/272/u/x"), Path("/opt/pbs")]
    assert compute_storage_directive(paths) == "gdata/xe2+scratch/xe2"
    assert compute_storage_directive([Path("/g/data/ab1/x"), Path("/g/data/xe2/y")]) == "gdata/ab1+gdata/xe2"
    assert compute_storage_directive([Path("/home/272/u"), Path("/g/data")]) == ""
