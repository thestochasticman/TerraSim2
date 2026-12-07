from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppEnvironment:
    """Where the app's pieces are on Gadi, and the ports it serves on.

    Attributes
    ----------
    repo : Path
        The TerraSim2 checkout the job runs from. Absolute.
    conda_exe : Path
        The ``conda`` executable the job activates the environment with. Absolute.
    jobs_dir : Path
        Where job scripts are written and where a job leaves its output,
        ``api.log`` and ``next.log``. Absolute.
    conda_env : str
        The conda environment's name, built from ``environment.yml``.
    troi_out_dir : Path, optional
        Exported as ``TROI_OUTDIR``: runs go to ``terrasim2_runs`` under
        it. Without it Troi's own default applies, which on Gadi is in
        the home directory and its small quota.
    troi_tmp_dir : Path, optional
        Exported as ``TROI_TMPDIR``, likewise.
    api_port : int, dimensionless
        The port the service listens on, on the compute node's loopback.
    viewer_port : int, dimensionless
        The port the viewer listens on, on every interface of the compute
        node, so a login node can forward to it.
    """

    repo: Path
    conda_exe: Path
    jobs_dir: Path
    conda_env: str = "borevitz_lab"
    troi_out_dir: Path | None = None
    troi_tmp_dir: Path | None = None
    api_port: int = 8000
    viewer_port: int = 3000

    def __post_init__(self):
        for field in ("repo", "conda_exe", "jobs_dir", "troi_out_dir", "troi_tmp_dir"):
            value = getattr(self, field)
            if value is None and field.startswith("troi_"):
                continue
            path = Path(value)
            if not path.is_absolute():
                raise ValueError(f"{field} must be an absolute path, got {value!r}")
            object.__setattr__(self, field, path)
        if not self.conda_env:
            raise ValueError("conda_env must be given")
        for field in ("api_port", "viewer_port"):
            value = getattr(self, field)
            if not isinstance(value, int) or not 1024 <= value <= 65535:
                raise ValueError(f"{field} must be an unprivileged port, 1024 to 65535, got {value!r}")
        if self.api_port == self.viewer_port:
            raise ValueError("the service and the viewer need different ports")

    def list_paths(self) -> list[Path]:
        """Every path the job touches, for working out which file systems it must mount."""
        paths = [self.repo, self.conda_exe, self.jobs_dir]
        return paths + [p for p in (self.troi_out_dir, self.troi_tmp_dir) if p is not None]


def t():
    """Paths are kept as absolute Paths, the Troi folders are optional, bad paths and ports are refused."""
    e = AppEnvironment(repo="/g/data/xe2/u/repo", conda_exe="/g/data/xe2/u/conda/bin/conda", jobs_dir=Path("/scratch/xe2/u/jobs"))
    assert e.repo == Path("/g/data/xe2/u/repo") and e.conda_env == "borevitz_lab" and (e.api_port, e.viewer_port) == (8000, 3000)
    assert e.list_paths() == [Path("/g/data/xe2/u/repo"), Path("/g/data/xe2/u/conda/bin/conda"), Path("/scratch/xe2/u/jobs")]
    with_troi = AppEnvironment(e.repo, e.conda_exe, e.jobs_dir, troi_out_dir="/g/data/xe2/u/out")
    assert with_troi.list_paths()[-1] == Path("/g/data/xe2/u/out") and with_troi.troi_tmp_dir is None
    good = dict(repo=e.repo, conda_exe=e.conda_exe, jobs_dir=e.jobs_dir)
    for bad in (dict(repo="relative/repo"), dict(troi_out_dir="out"), dict(conda_env=""), dict(api_port=80), dict(viewer_port=8000), dict(viewer_port="3000")):
        try:
            AppEnvironment(**{**good, **bad})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
