import subprocess
from unittest import SkipTest

from gadi.f.find_pbs_command import find_pbs_command


def stop_job(job_id: str) -> bool:
    """Ask the scheduler to end a job, queued or running.

    Parameters
    ----------
    job_id : str
        As ``submit_job`` returned it.

    Returns
    -------
    bool
        True when the scheduler accepted the request; False when it has
        no such job or the job had already finished.
    """
    done = subprocess.run([find_pbs_command("qdel"), job_id], capture_output=True, text=True)
    if done.returncode == 0:
        return True
    if "Unknown Job Id" in done.stderr or "Job has finished" in done.stderr:
        return False
    raise RuntimeError(f"qdel failed for {job_id}: {done.stderr.strip()}")


def t():
    """Stopping a job the scheduler never issued is False, not an error. Skipped where there is no PBS."""
    try:
        find_pbs_command("qdel")
    except FileNotFoundError as err:
        raise SkipTest("no PBS on this machine") from err
    assert stop_job("1.gadi-pbs") is False
