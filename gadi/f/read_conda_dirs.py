import json
import subprocess
from pathlib import Path
from unittest import SkipTest


def read_conda_dirs(conda_exe: Path) -> list[Path]:
    """The folders conda keeps environments and downloaded packages in.

    A job that builds an environment writes to these, so they must be on
    file systems the job mounts. Asked of conda itself
    (``conda config --show envs_dirs pkgs_dirs --json``), since they come
    from the user's configuration.

    Parameters
    ----------
    conda_exe : Path
        The conda executable.

    Returns
    -------
    list of Path
        The environment folders, then the package folders, as configured.
    """
    done = subprocess.run([str(conda_exe), "config", "--show", "envs_dirs", "pkgs_dirs", "--json"], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"conda config failed: {done.stderr.strip()}")
    shown = json.loads(done.stdout)
    return [Path(p) for p in (*shown.get("envs_dirs", []), *shown.get("pkgs_dirs", []))]


def t():
    """Where conda is at hand, it names at least one absolute folder of each kind. Skipped without conda."""
    import os

    conda_exe = os.environ.get("CONDA_EXE")
    if not conda_exe:
        raise SkipTest("no CONDA_EXE in this shell")
    dirs = read_conda_dirs(Path(conda_exe))
    assert len(dirs) >= 2 and all(p.is_absolute() for p in dirs)
    assert any(p.name == "envs" for p in dirs) and any(p.name == "pkgs" for p in dirs)
