import argparse
import getpass
import os
import shlex

from gadi.f.build_tunnel_command import build_tunnel_command
from gadi.f.compute_storage_directive import compute_storage_directive
from gadi.f.find_job import find_job
from gadi.f.read_app_environment import read_app_environment
from gadi.f.render_app_script import render_app_script
from gadi.f.submit_job import submit_job
from gadi.f.wait_for_job_host import wait_for_job_host
from gadi.k.app_environment import AppEnvironment
from gadi.k.job_status import JobStatus
from gadi.k.pbs_resources import PbsResources


def start_app(resources: PbsResources, environment: AppEnvironment, wait_seconds: float = 1800.0) -> JobStatus:
    """Serve TerraSim2 from a compute node: submit the app job unless one is already live, and wait for its node.

    A job of the same name that is queued or running is reused, so
    calling this twice does not start, and pay for, two.

    Usage, on a Gadi login node, from the repo root:
        python -m gadi.f.start_app [--queue normal] [--hours 4] [--ncpus 2] [--mem 8]

    It prints the job, its node, where the logs are and the ssh command
    to run on the laptop. Stop the job with ``qdel <job id>``.

    Parameters
    ----------
    resources : PbsResources
    environment : AppEnvironment
    wait_seconds : float, seconds
        How long to wait for the job to leave the queue.

    Returns
    -------
    JobStatus
        Running, with its host.
    """
    live = find_job(resources.name)
    job_id = live.job_id if live is not None else submit_job(render_app_script(resources, environment), environment.jobs_dir, resources.name)
    host = live.host if live is not None and live.is_running and live.host else wait_for_job_host(job_id, timeout_seconds=wait_seconds)
    return JobStatus(job_id, "running", host, resources.name)


def t():
    """What would be submitted from this shell is a whole script: storage worked out from the paths, and a tunnel
    command for its port. Submitting is not done here: it starts a job that is charged for."""
    from pathlib import Path

    environment = AppEnvironment(repo=Path("/g/data/xe2/u/repo"), conda_exe=Path("/g/data/xe2/u/conda/bin/conda"), jobs_dir=Path("/scratch/xe2/u/jobs"))
    resources = PbsResources(project="xe2", storage=compute_storage_directive(environment.list_paths()))
    script = render_app_script(resources, environment)
    assert "#PBS -l storage=gdata/xe2+scratch/xe2" in script and "#PBS -N ts2-app" in script
    assert _describe(JobStatus("9.gadi-pbs", "running", "gadi-cpu-clx-0540", "ts2-app"), environment, "ab1234").splitlines()[-1] == "open     http://localhost:3000/runs"
    assert "ssh -N -L 3000:gadi-cpu-clx-0540:3000 ab1234@gadi.nci.org.au" in _describe(JobStatus("9.gadi-pbs", "running", "gadi-cpu-clx-0540"), environment, "ab1234")


def _describe(status: JobStatus, environment: AppEnvironment, user: str) -> str:
    """What to tell the person who started it."""
    tunnel = shlex.join(build_tunnel_command(status.host or "", [environment.viewer_port], user))
    return "\n".join(
        [
            f"job      {status.job_id} on {status.host}",
            f"logs     {environment.jobs_dir}/api.log, next.log",
            f"stop     qdel {status.job_id}",
            f"laptop   {tunnel}",
            f"open     http://localhost:{environment.viewer_port}/runs",
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Serve TerraSim2 from a Gadi compute node.")
    parser.add_argument("--project", default=os.environ.get("PROJECT"), help="NCI project to charge; $PROJECT by default")
    parser.add_argument("--queue", default="normal")
    parser.add_argument("--hours", type=float, default=4.0, help="walltime")
    parser.add_argument("--ncpus", type=int, default=2)
    parser.add_argument("--mem", type=int, default=8, help="memory in GB")
    args = parser.parse_args()
    if not args.project:
        parser.error("no project: pass --project or set PROJECT")
    env = read_app_environment()
    res = PbsResources(project=args.project, storage=compute_storage_directive(env.list_paths()), queue=args.queue, ncpus=args.ncpus, mem_gb=args.mem, walltime_hours=args.hours)
    print(f"starting {res.name} on {res.queue}: {res.ncpus} cpus, {res.mem_gb} GB, {res.format_walltime()}; waiting for a node", flush=True)
    print(_describe(start_app(res, env), env, getpass.getuser()))
