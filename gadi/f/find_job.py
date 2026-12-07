import subprocess
from unittest import SkipTest

from gadi.f.find_pbs_command import find_pbs_command
from gadi.f.parse_job_statuses import parse_job_statuses
from gadi.k.job_status import JobStatus


def find_job(name: str, text: str | None = None) -> JobStatus | None:
    """The user's live job of a given name: a running one if there is one, else a queued one.

    Parameters
    ----------
    name : str
        The job name, ``PbsResources.name``.
    text : str, optional
        The output of ``qstat -f -F json`` when the caller already has
        it, for example fetched over ssh from a laptop. Without it the
        command is run here.

    Returns
    -------
    JobStatus or None
        None when no job of that name is queued or running. With several,
        the first running one, else the first queued one.
    """
    if text is None:
        done = subprocess.run([find_pbs_command("qstat"), "-f", "-F", "json"], capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"qstat failed: {done.stderr.strip()}")
        text = done.stdout
    live = [s for s in parse_job_statuses(text) if s.name == name and s.state in ("queued", "running")]
    running = [s for s in live if s.is_running]
    return (running or live or [None])[0]


def t():
    """From given qstat output: a running job wins over a queued one of the same name, finished jobs and other names
    are passed over, and nothing live gives None. Against the scheduler: a name never used gives None, where PBS exists."""
    import json

    jobs = {
        "1.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "F", "exec_host": "n0/0"},
        "2.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "Q"},
        "3.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "R", "exec_host": "n3/0*2"},
        "4.gadi-pbs": {"Job_Name": "other", "job_state": "R", "exec_host": "n4/0"},
    }
    found = find_job("ts2-app", json.dumps({"Jobs": jobs}))
    assert found is not None and (found.job_id, found.host) == ("3.gadi-pbs", "n3")
    del jobs["3.gadi-pbs"]
    queued = find_job("ts2-app", json.dumps({"Jobs": jobs}))
    assert queued is not None and queued.job_id == "2.gadi-pbs" and queued.host is None
    assert find_job("absent", json.dumps({"Jobs": jobs})) is None and find_job("ts2-app", "") is None
    try:
        find_pbs_command("qstat")
    except FileNotFoundError as err:
        raise SkipTest("no PBS on this machine; the parsing half passed") from err
    assert find_job("ts2-no-such-job") is None
