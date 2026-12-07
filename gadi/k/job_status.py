from dataclasses import dataclass

STATES = ("queued", "running", "finished", "unknown")


@dataclass(frozen=True)
class JobStatus:
    """Where a PBS job is in its life.

    Attributes
    ----------
    job_id : str
        As ``qsub`` printed it, for example ``"186179690.gadi-pbs"``.
    state : str
        ``"queued"`` (waiting or held), ``"running"`` (on a node, or
        leaving it), ``"finished"``, or ``"unknown"`` when the scheduler
        no longer knows the job or reports a state this code does not.
    host : str, optional
        The compute node the job runs on, for example
        ``"gadi-cpu-clx-0540"``: the first node of a job on several.
        Present while running, and for a finished job the scheduler
        still remembers.
    name : str, optional
        The job's name.
    """

    job_id: str
    state: str
    host: str | None = None
    name: str | None = None

    def __post_init__(self):
        if self.state not in STATES:
            raise ValueError(f"state must be one of {STATES}, got {self.state!r}")

    @property
    def is_running(self) -> bool:
        return self.state == "running"


def t():
    """A status carries its state and host; an unlisted state is refused."""
    s = JobStatus("1.gadi-pbs", "running", "gadi-cpu-clx-0540", "ts2-app")
    assert s.is_running and s.host == "gadi-cpu-clx-0540"
    assert not JobStatus("1.gadi-pbs", "queued").is_running and JobStatus("1.gadi-pbs", "unknown").host is None
    try:
        JobStatus("1.gadi-pbs", "R")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for a raw PBS state")
