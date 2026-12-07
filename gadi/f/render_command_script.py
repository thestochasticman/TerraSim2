import shlex

from gadi.k.app_environment import AppEnvironment
from gadi.k.pbs_resources import PbsResources


def render_command_script(resources: PbsResources, environment: AppEnvironment, command: list[str], variables: dict[str, str] | None = None) -> str:
    """The PBS job script that runs one command from the repository in the conda environment.

    The job activates the environment, exports the given variables,
    changes to the repository and runs the command; the job's exit
    status is the command's.

    Parameters
    ----------
    resources : PbsResources
    environment : AppEnvironment
        Gives the conda executable, the environment's name and the repository.
    command : list of str
        The program and its arguments, for example
        ``["python", "-m", "oznet.f.download_archive"]``. Quoted for the shell.
    variables : dict, optional
        Environment variables to export first, for example ``{"OZNET_DIR": "/g/data/..."}``.

    Returns
    -------
    str
        The script, ending in a newline.
    """
    if not command:
        raise ValueError("a command is needed")
    q = shlex.quote
    lines = [
        "#!/bin/bash",
        *resources.render_directives(),
        f"# Run a command from the repository in the {environment.conda_env} environment.",
        "# Written by gadi.f.render_command_script; edit that, not this.",
        f'eval "$({q(str(environment.conda_exe))} shell.bash hook)"',
        f"conda activate {q(environment.conda_env)} || exit 1",
        *(f"export {name}={q(value)}" for name, value in (variables or {}).items()),
        f"cd {q(str(environment.repo))} || exit 1",
        shlex.join(command),
    ]
    return "\n".join(lines) + "\n"


def t():
    """The command runs last, from the repository, after activation and the exports; arguments with spaces are
    quoted; an empty command is refused."""
    from pathlib import Path

    resources = PbsResources(project="xe2", storage="gdata/xe2", name="ts2-oznet", queue="copyq", ncpus=1)
    environment = AppEnvironment(repo=Path("/g/data/xe2/u/TerraSim2"), conda_exe=Path("/g/data/xe2/u/conda/bin/conda"), jobs_dir=Path("/g/data/xe2/u/jobs"))
    lines = render_command_script(resources, environment, ["python", "-m", "oznet.f.download_archive", "--root", "/g/data/xe2/u/my data"], {"OZNET_DIR": "/g/data/xe2/u/oznet"}).splitlines()
    assert lines[0] == "#!/bin/bash" and "#PBS -q copyq" in lines and "#PBS -N ts2-oznet" in lines
    assert lines[-4:] == ["conda activate borevitz_lab || exit 1", "export OZNET_DIR=/g/data/xe2/u/oznet", "cd /g/data/xe2/u/TerraSim2 || exit 1", "python -m oznet.f.download_archive --root '/g/data/xe2/u/my data'"]
    assert not any(line.startswith("export") for line in render_command_script(resources, environment, ["true"]).splitlines())
    try:
        render_command_script(resources, environment, [])
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for an empty command")
