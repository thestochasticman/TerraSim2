import argparse
import shlex
import subprocess

from gadi.f.build_tunnel_command import build_tunnel_command
from gadi.f.find_job import find_job
from gadi.f.find_pbs_command import PBS_BIN

APP_JOB = "ts2-app"


def open_tunnel(user: str | None = None, login_host: str = "gadi.nci.org.au", port: int = 3000, name: str = APP_JOB) -> int:
    """From the laptop: find the running app job on Gadi and forward the viewer's port to it.

    Asks the scheduler over ssh for the user's jobs, picks the one named
    ``name``, and runs the ssh command of ``build_tunnel_command`` in the
    foreground until interrupted. Two ssh connections are made, so
    without an ssh agent or key the password is asked for twice.

    Usage, on the laptop, from the repo root (standard library only):
        python -m gadi.f.open_tunnel --user ab1234

    Parameters
    ----------
    user : str, optional
        The NCI username; ssh's own configuration without it.
    login_host : str
    port : int, dimensionless
        The viewer's port, forwarded to the same port here.
    name : str
        The app job's name.

    Returns
    -------
    int
        ssh's exit status once the tunnel closes.
    """
    target = f"{user}@{login_host}" if user else login_host
    listed = subprocess.run(["ssh", target, f"{PBS_BIN}/qstat -f -F json"], capture_output=True, text=True)
    if listed.returncode != 0:
        raise RuntimeError(f"could not list jobs on {login_host}: {listed.stderr.strip()}")
    job = find_job(name, _keep_json(listed.stdout))
    if job is None:
        raise RuntimeError(f"no {name} job is queued or running on {login_host}; start one there with `python -m gadi.f.start_app`")
    if not job.is_running or not job.host:
        raise RuntimeError(f"job {job.job_id} is still queued; try again once it runs")
    command = build_tunnel_command(job.host, [port], user, login_host)
    print(f"job {job.job_id} on {job.host}\n{shlex.join(command)}\nopen http://localhost:{port}/runs   (Ctrl-C closes the tunnel)", flush=True)
    return subprocess.call(command)


def _keep_json(text: str) -> str:
    """A login shell may print a banner before the command's output; keep from the first brace on."""
    start = text.find("{")
    return text[start:] if start >= 0 else ""


def t():
    """A banner before qstat's JSON is dropped and the job is still found; output with no JSON reads as no jobs.
    The ssh connections themselves are the laptop's to prove."""
    banner = "Welcome to Gadi\nlast login ...\n" + '{"Jobs": {"3.gadi-pbs": {"Job_Name": "ts2-app", "job_state": "R", "exec_host": "gadi-cpu-clx-0540/0*2"}}}'
    job = find_job(APP_JOB, _keep_json(banner))
    assert job is not None and job.host == "gadi-cpu-clx-0540"
    assert _keep_json("no jobs here\n") == "" and find_job(APP_JOB, _keep_json("no jobs here\n")) is None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Forward the TerraSim2 viewer from Gadi to this machine.")
    parser.add_argument("--user", default=None, help="NCI username; ssh's configuration by default")
    parser.add_argument("--login-host", default="gadi.nci.org.au")
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    raise SystemExit(open_tunnel(args.user, args.login_host, args.port))
