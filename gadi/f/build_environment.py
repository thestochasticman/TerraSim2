import argparse
import os
from pathlib import Path

from gadi.f.compute_storage_directive import compute_storage_directive
from gadi.f.find_job import find_job
from gadi.f.parse_environment_spec import parse_environment_spec
from gadi.f.read_app_environment import read_app_environment
from gadi.f.read_conda_dirs import read_conda_dirs
from gadi.f.render_environment_script import render_environment_script
from gadi.f.submit_job import submit_job
from gadi.k.app_environment import AppEnvironment
from gadi.k.pbs_resources import PbsResources

# The lab packages troi_ingest calls, by the name of their checkout.
LAB_REPOS = ("troi", "pysilo", "pyslga", "pycopdem", "pysentinel2")
ENVIRONMENT_JOB = "ts2-env"


def build_environment(environment: AppEnvironment, project: str, lab_root: Path | None = None, walltime_hours: float = 2.0) -> str:
    """Build, or bring up to date, the conda environment on Gadi by submitting a job for it.

    Reads ``{repo}/environment.yml``, renders the job with
    ``render_environment_script`` for the ``copyq`` queue (1 core, 16 GB)
    and submits it. The job mounts the file systems of the repository,
    conda's own folders and the lab checkouts. A build already queued or
    running is returned instead of starting a second.

    Usage, on a Gadi login node, from the repo root:
        python -m gadi.f.build_environment [--lab-root <folder of the lab checkouts>] [--hours 2]

    Follow it with ``qstat <job id>``; the job's output file in
    ``jobs_dir`` ends with ``READY <name>`` when it worked. On 7 December
    2026 the first build took 46 minutes.

    Parameters
    ----------
    environment : AppEnvironment
    project : str
        The NCI project to charge.
    lab_root : Path, optional
        The folder holding the lab checkouts named in ``LAB_REPOS``; the
        repository's parent by default. Every one must be there.
    walltime_hours : float, hours

    Returns
    -------
    str
        The job id.
    """
    live = find_job(ENVIRONMENT_JOB)
    if live is not None:
        return live.job_id
    spec = parse_environment_spec((environment.repo / "environment.yml").read_text())
    lab_repos = _list_lab_repos(environment.repo.parent if lab_root is None else Path(lab_root))
    storage = compute_storage_directive([*environment.list_paths(), *read_conda_dirs(environment.conda_exe), *lab_repos])
    resources = PbsResources(project=project, storage=storage, name=ENVIRONMENT_JOB, queue="copyq", ncpus=1, mem_gb=16, jobfs_gb=2, walltime_hours=walltime_hours)
    return submit_job(render_environment_script(resources, environment, spec, lab_repos), environment.jobs_dir, ENVIRONMENT_JOB)


def _list_lab_repos(lab_root: Path) -> list[Path]:
    """The lab checkouts under a folder, refusing a missing one before a job is spent finding out."""
    repos = [Path(lab_root) / name for name in LAB_REPOS]
    missing = [str(p) for p in repos if not (p / "pyproject.toml").exists()]
    if missing:
        raise FileNotFoundError(f"lab checkouts not found: {', '.join(missing)}; clone them or pass --lab-root")
    return repos


def t():
    """The lab checkouts are listed in order under a root and a missing one is named before anything is submitted.
    Submitting is not done here: it starts a job that is charged for."""
    import tempfile

    root = Path(tempfile.mkdtemp())
    for name in LAB_REPOS[:-1]:
        (root / name).mkdir()
        (root / name / "pyproject.toml").write_text("")
    try:
        _list_lab_repos(root)
    except FileNotFoundError as err:
        assert "pysentinel2" in str(err) and "pysilo," not in str(err)
    else:
        raise AssertionError("expected FileNotFoundError for a missing checkout")
    (root / LAB_REPOS[-1]).mkdir()
    (root / LAB_REPOS[-1] / "pyproject.toml").write_text("")
    assert _list_lab_repos(root) == [root / name for name in LAB_REPOS]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the TerraSim2 conda environment on Gadi in a copyq job.")
    parser.add_argument("--project", default=os.environ.get("PROJECT"), help="NCI project to charge; $PROJECT by default")
    parser.add_argument("--lab-root", type=Path, default=None, help="folder holding the lab checkouts; the repository's parent by default")
    parser.add_argument("--hours", type=float, default=2.0, help="walltime")
    args = parser.parse_args()
    if not args.project:
        parser.error("no project: pass --project or set PROJECT")
    env = read_app_environment()
    job = build_environment(env, args.project, args.lab_root, args.hours)
    print(f"job      {job}\nfollow   qstat {job}\noutput   {env.jobs_dir}/{ENVIRONMENT_JOB}.o{job.split('.')[0]}   (ends with READY {env.conda_env})")
