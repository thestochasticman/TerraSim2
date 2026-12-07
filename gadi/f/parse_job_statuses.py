import json

from gadi.k.job_status import JobStatus

# PBS's one-letter job states: waiting or held; on a node (E is exiting, B a running array); done (X a finished subjob).
QUEUED = frozenset("QHWTS")
RUNNING = frozenset("REB")
FINISHED = frozenset("FX")


def parse_job_statuses(text: str) -> list[JobStatus]:
    """Every job in the JSON that ``qstat -f -F json`` prints.

    Parameters
    ----------
    text : str
        The command's standard output. ``qstat`` prints a ``Jobs`` object
        keyed by job id, each with ``job_state`` (one letter),
        ``Job_Name`` and, once placed on a node, ``exec_host`` in the
        form ``node/cpu[*count][+node/cpu...]``. With no jobs to list
        there is no ``Jobs`` key, or no output at all.

    Returns
    -------
    list of JobStatus
        In the order printed. A state this code does not know is ``"unknown"``.
    """
    if not text.strip():
        return []
    statuses = []
    for job_id, job in json.loads(text).get("Jobs", {}).items():
        letter = job.get("job_state", "")
        state = "queued" if letter in QUEUED else "running" if letter in RUNNING else "finished" if letter in FINISHED else "unknown"
        exec_host = job.get("exec_host")
        host = exec_host.split("+")[0].split("/")[0] if exec_host else None
        statuses.append(JobStatus(job_id, state, host, job.get("Job_Name")))
    return statuses


def t():
    """Queued, running and finished jobs are told apart and a running job's node is read from exec_host, in the
    shapes Gadi's qstat printed on 7 December 2026; an odd state is unknown; no jobs is an empty list."""
    text = json.dumps(
        {
            "timestamp": 1796606356,
            "pbs_server": "gadi-pbs-01",
            "Jobs": {
                "1.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "Q", "queue": "normal-exec"},
                "2.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "R", "exec_host": "gadi-cpu-clx-0540/2", "exec_vnode": "(gadi-cpu-clx-0540:ncpus=1)"},
                "3.gadi-pbs": {"Job_Name": "wide", "job_state": "R", "exec_host": "gadi-cpu-clx-0001/0*48+gadi-cpu-clx-0002/0*48"},
                "4.gadi-pbs": {"Job_Name": "done", "job_state": "F", "exec_host": "gadi-cpu-clx-0003/1"},
                "5.gadi-pbs": {"Job_Name": "held", "job_state": "H"},
                "6.gadi-pbs": {"job_state": "?"},
            },
        }
    )
    got = parse_job_statuses(text)
    assert [(s.job_id, s.state, s.host, s.name) for s in got] == [
        ("1.gadi-pbs", "queued", None, "ts2-app"),
        ("2.gadi-pbs", "running", "gadi-cpu-clx-0540", "ts2-app"),
        ("3.gadi-pbs", "running", "gadi-cpu-clx-0001", "wide"),
        ("4.gadi-pbs", "finished", "gadi-cpu-clx-0003", "done"),
        ("5.gadi-pbs", "queued", None, "held"),
        ("6.gadi-pbs", "unknown", None, None),
    ]
    assert parse_job_statuses("") == [] and parse_job_statuses('{"timestamp": 1, "pbs_server": "gadi-pbs-01"}') == []
