from dataclasses import dataclass


@dataclass(frozen=True)
class PbsResources:
    """What a PBS job asks the scheduler for.

    Attributes
    ----------
    project : str
        The NCI project the job is charged to, for example ``"xe2"``.
    storage : str
        The file systems the job mounts, in PBS's form, for example
        ``"gdata/xe2+scratch/xe2"``. A path outside them does not exist
        inside the job.
    name : str
        The job's name, what ``qstat`` lists it under and what
        ``find_job`` looks for. No spaces, at most 15 characters.
    queue : str
        The queue: ``"normal"`` for ordinary work, ``"express"`` to start
        sooner at a higher charge, ``"copyq"`` for nodes that reach the
        internet.
    ncpus : int, dimensionless
        Cores. Positive.
    mem_gb : int, gigabytes
        Memory. Positive.
    jobfs_gb : int, gigabytes
        Node-local scratch disk. Positive.
    walltime_hours : float, hours
        How long the job may run before the scheduler kills it. Positive.
    """

    project: str
    storage: str
    name: str = "ts2-app"
    queue: str = "normal"
    ncpus: int = 2
    mem_gb: int = 8
    jobfs_gb: int = 2
    walltime_hours: float = 4.0

    def __post_init__(self):
        if not self.project or not self.storage:
            raise ValueError("project and storage must be given")
        if not self.name or len(self.name) > 15 or any(c.isspace() for c in self.name):
            raise ValueError(f"name must be 1 to 15 characters without spaces, got {self.name!r}")
        if not self.queue:
            raise ValueError("queue must be given")
        for field in ("ncpus", "mem_gb", "jobfs_gb"):
            value = getattr(self, field)
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"{field} must be a positive integer, got {value!r}")
        if not self.walltime_hours > 0:
            raise ValueError(f"walltime_hours must be positive, got {self.walltime_hours}")

    def format_walltime(self) -> str:
        """The walltime as PBS writes it, ``HH:MM:SS``, rounded to the second."""
        seconds = round(self.walltime_hours * 3600)
        return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"

    def render_directives(self) -> list[str]:
        """The ``#PBS`` lines of a job script for these resources, in a fixed order.

        The job starts in the directory it was submitted from (``-l wd``)
        and writes its output and errors to one file there (``-j oe``).
        """
        return [
            f"#PBS -P {self.project}",
            f"#PBS -q {self.queue}",
            f"#PBS -l ncpus={self.ncpus}",
            f"#PBS -l mem={self.mem_gb}GB",
            f"#PBS -l jobfs={self.jobfs_gb}GB",
            f"#PBS -l walltime={self.format_walltime()}",
            f"#PBS -l storage={self.storage}",
            "#PBS -l wd",
            f"#PBS -N {self.name}",
            "#PBS -j oe",
        ]


def t():
    """Defaults are a small job on the normal queue; the directives carry every field; bad values are refused; frozen."""
    r = PbsResources(project="xe2", storage="gdata/xe2")
    assert (r.name, r.queue, r.ncpus, r.mem_gb, r.jobfs_gb, r.walltime_hours) == ("ts2-app", "normal", 2, 8, 2, 4.0)
    assert r.format_walltime() == "04:00:00"
    assert PbsResources("xe2", "gdata/xe2", walltime_hours=0.25).format_walltime() == "00:15:00"
    assert PbsResources("xe2", "gdata/xe2", walltime_hours=1.51).format_walltime() == "01:30:36"
    assert r.render_directives() == [
        "#PBS -P xe2",
        "#PBS -q normal",
        "#PBS -l ncpus=2",
        "#PBS -l mem=8GB",
        "#PBS -l jobfs=2GB",
        "#PBS -l walltime=04:00:00",
        "#PBS -l storage=gdata/xe2",
        "#PBS -l wd",
        "#PBS -N ts2-app",
        "#PBS -j oe",
    ]
    for bad in (dict(project=""), dict(storage=""), dict(name="has space"), dict(name="x" * 16), dict(queue=""), dict(ncpus=0), dict(mem_gb=1.5), dict(walltime_hours=0)):
        try:
            PbsResources(**{"project": "xe2", "storage": "gdata/xe2", **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
    try:
        r.ncpus = 4  # type: ignore[misc]
    except AttributeError:
        pass
    else:
        raise AssertionError("expected resources to be frozen")
