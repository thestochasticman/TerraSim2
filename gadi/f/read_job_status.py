import subprocess
from unittest import SkipTest

from gadi.f.find_pbs_command import find_pbs_command
from gadi.f.parse_job_statuses import parse_job_statuses
from gadi.k.job_status import JobStatus


def read_job_status(job_id: str) -> JobStatus:
    """Ask the scheduler where a job is.

    Runs ``qstat -x -f -F json <job_id>``; ``-x`` includes jobs that have
    finished, for as long as the scheduler keeps them.

    Parameters
    ----------
    job_id : str
        As ``submit_job`` returned it.

    Returns
    -------
    JobStatus
        ``"unknown"`` when the scheduler has no such job, which is also
        what a job finished long ago looks like.
    """
    done = subprocess.run([find_pbs_command("qstat"), "-x", "-f", "-F", "json", job_id], capture_output=True, text=True)
    if done.returncode != 0:
        if "Unknown Job Id" in done.stderr:
            return JobStatus(job_id, "unknown")
        raise RuntimeError(f"qstat failed for {job_id}: {done.stderr.strip()}")
    statuses = parse_job_statuses(done.stdout)
    return statuses[0] if statuses else JobStatus(job_id, "unknown")


def t():
    """A job id the scheduler never issued reads as unknown. Skipped where there is no PBS."""
    try:
        find_pbs_command("qstat")
    except FileNotFoundError as err:
        raise SkipTest("no PBS on this machine") from err
    status = read_job_status("1.gadi-pbs")
    assert status.state == "unknown" and status.host is None and status.job_id == "1.gadi-pbs"
