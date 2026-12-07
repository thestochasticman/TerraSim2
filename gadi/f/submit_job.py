import subprocess
from pathlib import Path
from unittest import SkipTest

from gadi.f.find_pbs_command import find_pbs_command


def submit_job(script: str, folder: Path, name: str) -> str:
    """Write a job script and hand it to the scheduler.

    The script goes to ``{folder}/{name}.pbs`` and ``qsub`` is run from
    ``folder``, so a script with ``-l wd`` runs there and leaves its
    output file there.

    Parameters
    ----------
    script : str
        The whole job script.
    folder : Path
        Created if missing.
    name : str
        The script's file name without the suffix.

    Returns
    -------
    str
        The job id ``qsub`` printed, for example ``"186179690.gadi-pbs"``.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.pbs"
    path.write_text(script)
    done = subprocess.run([find_pbs_command("qsub"), path.name], cwd=folder, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"qsub refused {path}: {done.stderr.strip()}")
    return done.stdout.strip()


def t():
    """A script the scheduler must refuse (no such queue) raises with qsub's message, and the script is left on disk
    to read; nothing is queued. Skipped where there is no PBS. A real submission is start_app's to prove."""
    import tempfile

    try:
        find_pbs_command("qsub")
    except FileNotFoundError as err:
        raise SkipTest("no PBS on this machine") from err
    folder = Path(tempfile.mkdtemp()) / "jobs"
    script = "#!/bin/bash\n#PBS -q no-such-queue-ts2\n#PBS -l walltime=00:01:00\ntrue\n"
    try:
        submit_job(script, folder, "refused")
    except RuntimeError as err:
        assert "qsub refused" in str(err)
    else:
        raise AssertionError("expected qsub to refuse an unknown queue")
    assert (folder / "refused.pbs").read_text() == script
