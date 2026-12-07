import argparse
import os
from pathlib import Path

from gadi.f.compute_storage_directive import compute_storage_directive
from gadi.f.find_job import find_job
from gadi.f.read_app_environment import read_app_environment
from gadi.f.render_command_script import render_command_script
from gadi.f.submit_job import submit_job
from gadi.k.app_environment import AppEnvironment
from gadi.k.pbs_resources import PbsResources


def submit_command(command: list[str], resources: PbsResources, environment: AppEnvironment, variables: dict[str, str] | None = None) -> str:
    """Run one command from the repository as a PBS job, unless a job of that name is already live.

    Usage, on a Gadi login node, from the repo root:
        python -m gadi.f.submit_command --name ts2-oznet --queue copyq --hours 10 [--ncpus 1] [--mem 4]
            [--set NAME=VALUE ...] [--path <extra folder to mount> ...] -- <command> [args ...]

    The job's output goes to ``{jobs_dir}/{name}.o<job number>``.

    Parameters
    ----------
    command : list of str
    resources : PbsResources
        Its name identifies the job; a queued or running job of the same
        name is returned instead of submitting again.
    environment : AppEnvironment
    variables : dict, optional
        Environment variables for the command.

    Returns
    -------
    str
        The job id.
    """
    live = find_job(resources.name)
    if live is not None:
        return live.job_id
    return submit_job(render_command_script(resources, environment, command, variables), environment.jobs_dir, resources.name)


def t():
    """The storage a command job mounts covers folders named beside the environment's own, and NAME=VALUE pairs
    split at the first equals sign. Submitting is not done here: it starts a job that is charged for."""
    environment = AppEnvironment(repo=Path("/g/data/xe2/u/TerraSim2"), conda_exe=Path("/g/data/xe2/u/conda/bin/conda"), jobs_dir=Path("/g/data/xe2/u/jobs"))
    assert compute_storage_directive([*environment.list_paths(), Path("/scratch/ab1/u/oznet")]) == "gdata/xe2+scratch/ab1"
    assert _split_variables(["OZNET_DIR=/g/data/xe2/u/oznet", "FLAG=a=b"]) == {"OZNET_DIR": "/g/data/xe2/u/oznet", "FLAG": "a=b"}
    try:
        _split_variables(["no-equals"])
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for a pair without an equals sign")


def _split_variables(pairs: list[str]) -> dict[str, str]:
    """``NAME=VALUE`` strings as a dict."""
    variables = {}
    for pair in pairs:
        name, equals, value = pair.partition("=")
        if not name or not equals:
            raise ValueError(f"expected NAME=VALUE, got {pair!r}")
        variables[name] = value
    return variables


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run a command from the repository as a PBS job.")
    parser.add_argument("--name", required=True, help="job name, at most 15 characters")
    parser.add_argument("--project", default=os.environ.get("PROJECT"), help="NCI project to charge; $PROJECT by default")
    parser.add_argument("--queue", default="normal")
    parser.add_argument("--hours", type=float, default=1.0, help="walltime")
    parser.add_argument("--ncpus", type=int, default=1)
    parser.add_argument("--mem", type=int, default=4, help="memory in GB")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="environment variable for the command; repeatable")
    parser.add_argument("--path", action="append", default=[], type=Path, help="extra folder the job must mount; repeatable")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- then the command and its arguments")
    args = parser.parse_args()
    words = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not args.project or not words:
        parser.error("a project (--project or $PROJECT) and a command after -- are needed")
    env = read_app_environment()
    given = _split_variables(args.set)
    mounts = [*env.list_paths(), *args.path, *(Path(v) for v in given.values() if v.startswith("/"))]
    res = PbsResources(project=args.project, storage=compute_storage_directive(mounts), name=args.name, queue=args.queue, ncpus=args.ncpus, mem_gb=args.mem, walltime_hours=args.hours)
    job = submit_command(words, res, env, given)
    print(f"job      {job}\nfollow   qstat {job}\noutput   {env.jobs_dir}/{args.name}.o{job.split('.')[0]}")
