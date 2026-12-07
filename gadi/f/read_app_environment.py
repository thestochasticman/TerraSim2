import os
from collections.abc import Mapping
from pathlib import Path

from gadi.k.app_environment import AppEnvironment

REPO = Path(__file__).resolve().parents[2]


def read_app_environment(variables: Mapping[str, str] | None = None, repo: Path = REPO) -> AppEnvironment:
    """The app's environment as this shell describes it.

    Read from environment variables, so nothing about one user's
    directories is written into the repository:

    - ``CONDA_EXE``: the conda executable; set by conda itself in any shell where conda works. Required.
    - ``TERRASIM2_CONDA_ENV``: the environment's name; ``borevitz_lab`` by default.
    - ``TERRASIM2_GADI_JOBS``: where job scripts and logs go; ``{repo}/.gadi`` by default, which git ignores.
    - ``TROI_OUTDIR``, ``TROI_TMPDIR``: passed on to the job when set; Troi's own defaults apply otherwise.
    - ``TERRASIM2_API_PORT``, ``TERRASIM2_VIEWER_PORT``: 8000 and 3000 by default.

    Parameters
    ----------
    variables : mapping, optional
        The variables to read; the process environment by default.
    repo : Path
        The checkout the job runs from; this one by default.

    Returns
    -------
    AppEnvironment
    """
    env = os.environ if variables is None else variables
    conda_exe = env.get("CONDA_EXE")
    if not conda_exe:
        raise ValueError("CONDA_EXE is not set: run this from a shell where conda is initialised")
    return AppEnvironment(
        repo=Path(repo),
        conda_exe=Path(conda_exe),
        jobs_dir=Path(env.get("TERRASIM2_GADI_JOBS") or Path(repo) / ".gadi"),
        conda_env=env.get("TERRASIM2_CONDA_ENV") or "borevitz_lab",
        troi_out_dir=Path(env["TROI_OUTDIR"]) if env.get("TROI_OUTDIR") else None,
        troi_tmp_dir=Path(env["TROI_TMPDIR"]) if env.get("TROI_TMPDIR") else None,
        api_port=int(env.get("TERRASIM2_API_PORT") or 8000),
        viewer_port=int(env.get("TERRASIM2_VIEWER_PORT") or 3000),
    )


def t():
    """With only CONDA_EXE the defaults apply and the repo is this checkout; every variable is honoured; no conda is refused."""
    plain = read_app_environment({"CONDA_EXE": "/g/data/xe2/u/conda/bin/conda"})
    assert plain.repo == REPO and (REPO / "gadi" / "f" / "read_app_environment.py").exists()
    assert plain.jobs_dir == REPO / ".gadi" and plain.conda_env == "borevitz_lab" and plain.troi_out_dir is None and (plain.api_port, plain.viewer_port) == (8000, 3000)
    full = read_app_environment(
        {"CONDA_EXE": "/c/bin/conda", "TERRASIM2_CONDA_ENV": "other", "TERRASIM2_GADI_JOBS": "/scratch/xe2/u/jobs", "TROI_OUTDIR": "/g/data/xe2/u/out", "TROI_TMPDIR": "/g/data/xe2/u/tmp", "TERRASIM2_API_PORT": "8100", "TERRASIM2_VIEWER_PORT": "3100"},
        repo=Path("/g/data/xe2/u/repo"),
    )
    assert full.conda_env == "other" and full.jobs_dir == Path("/scratch/xe2/u/jobs") and full.troi_out_dir == Path("/g/data/xe2/u/out") and full.troi_tmp_dir == Path("/g/data/xe2/u/tmp")
    assert (full.api_port, full.viewer_port) == (8100, 3100) and full.repo == Path("/g/data/xe2/u/repo")
    try:
        read_app_environment({})
    except ValueError as err:
        assert "CONDA_EXE" in str(err)
    else:
        raise AssertionError("expected ValueError without CONDA_EXE")
