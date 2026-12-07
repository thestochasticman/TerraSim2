import time
from collections.abc import Callable

from gadi.f.read_job_status import read_job_status
from gadi.k.job_status import JobStatus


def wait_for_job_host(job_id: str, timeout_seconds: float = 1800.0, poll_seconds: float = 5.0, read: Callable[[str], JobStatus] = read_job_status) -> str:
    """Wait until a job is running and return the compute node it is on.

    Parameters
    ----------
    job_id : str
        As ``submit_job`` returned it.
    timeout_seconds : float, seconds
        How long to wait in the queue before giving up. The job is left queued.
    poll_seconds : float, seconds
        The pause between questions to the scheduler.
    read : callable
        ``job_id -> JobStatus``; the scheduler by default.

    Returns
    -------
    str
        The node's name.

    Raises
    ------
    RuntimeError
        When the job finished or vanished before it was seen running.
    TimeoutError
        When it is still queued after ``timeout_seconds``.
    """
    deadline = time.monotonic() + timeout_seconds
    while True:
        status = read(job_id)
        if status.is_running and status.host:
            return status.host
        if status.state in ("finished", "unknown"):
            raise RuntimeError(f"job {job_id} is {status.state} without having been seen running; read its output file")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"job {job_id} is still {status.state} after {timeout_seconds:g} s; it stays in the queue")
        time.sleep(poll_seconds)


def t():
    """With a scripted scheduler: queued, queued, running returns the node after three questions; a job that
    finishes first raises; one that stays queued times out."""
    answers = iter([JobStatus("7", "queued"), JobStatus("7", "queued"), JobStatus("7", "running", "gadi-cpu-clx-0540")])
    asked = []

    def read(job_id):
        asked.append(job_id)
        return next(answers)

    assert wait_for_job_host("7", poll_seconds=0.0, read=read) == "gadi-cpu-clx-0540" and asked == ["7", "7", "7"]
    try:
        wait_for_job_host("7", poll_seconds=0.0, read=lambda job_id: JobStatus(job_id, "finished", "n1"))
    except RuntimeError as err:
        assert "finished" in str(err)
    else:
        raise AssertionError("expected RuntimeError for a job that finished unseen")
    try:
        wait_for_job_host("7", timeout_seconds=0.0, poll_seconds=0.0, read=lambda job_id: JobStatus(job_id, "queued"))
    except TimeoutError as err:
        assert "still queued" in str(err)
    else:
        raise AssertionError("expected TimeoutError")
