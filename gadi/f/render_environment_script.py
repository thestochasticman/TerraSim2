import shlex
from pathlib import Path

from gadi.k.app_environment import AppEnvironment
from gadi.k.environment_spec import EnvironmentSpec
from gadi.k.pbs_resources import PbsResources


def render_environment_script(resources: PbsResources, environment: AppEnvironment, spec: EnvironmentSpec, lab_repos: list[Path]) -> str:
    """The PBS job script that builds the conda environment on a node with the memory and the network for it.

    A Gadi login node kills the conda solve at about 4 GB, so the build
    is a job; it must run on a queue whose nodes reach the internet
    (``copyq``). The job:

    1. creates the environment ``environment.conda_env`` from the spec's
       packages, or, when an environment of that name exists, installs
       the packages into it, so nothing already there is thrown away;
       with the libmamba solver and only the spec's channels, whatever
       the user's own conda configuration adds;
    2. installs each lab package from its checkout, editable and without
       its dependencies, which are the conda packages;
    3. prints the Python and Node versions and ``READY <name>``.

    Any step failing ends the job with a non-zero status and no READY line.

    Parameters
    ----------
    resources : PbsResources
        Its queue should be ``copyq``.
    environment : AppEnvironment
        Gives the conda executable and the environment's name.
    spec : EnvironmentSpec
        Channels and packages. Its own name is not used: the environment
        built is the one the app job will activate.
    lab_repos : list of Path
        Checkouts to install with ``pip install --no-deps -e``; may be empty.

    Returns
    -------
    str
        The script, ending in a newline.
    """
    q = shlex.quote
    conda = q(str(environment.conda_exe))
    name = q(environment.conda_env)
    channels = " ".join(f"-c {q(c)}" for c in spec.channels)
    solve = f"-y -q -n {name} --solver libmamba --override-channels {channels} --strict-channel-priority {' '.join(q(p) for p in spec.packages)}"
    lines = [
        "#!/bin/bash",
        *resources.render_directives(),
        f"# Build the {environment.conda_env} conda environment: the solve needs more memory than a login node allows.",
        "# Written by gadi.f.render_environment_script; edit that, not this.",
        f"if {conda} env list | awk '{{print $1}}' | grep -qx {name}; then",
        f"  {conda} install {solve} || exit 1",
        "else",
        f"  {conda} create {solve} || exit 1",
        "fi",
        f'eval "$({conda} shell.bash hook)"',
        f"conda activate {name} || exit 1",
    ]
    if lab_repos:
        lines.append(f"pip install -q --no-deps {' '.join(f'-e {q(str(p))}' for p in lab_repos)} || exit 1")
    lines += [
        "python --version || exit 1",
        'command -v node > /dev/null && echo "node $(node --version)"',
        f"echo READY {name}",
    ]
    return "\n".join(lines) + "\n"


def t():
    """The script creates or installs with the same solve arguments, quotes a version bound, installs the lab
    checkouts editable after activating, and says READY last; with no lab checkouts pip is not run."""
    resources = PbsResources(project="xe2", storage="gdata/xe2", name="ts2-env", queue="copyq", ncpus=1, mem_gb=16)
    environment = AppEnvironment(repo=Path("/g/data/xe2/u/TerraSim2"), conda_exe=Path("/g/data/xe2/u/conda/bin/conda"), jobs_dir=Path("/g/data/xe2/u/jobs"))
    spec = EnvironmentSpec("ignored", ["conda-forge"], ["python=3.11", "zarr>=3"])
    script = render_environment_script(resources, environment, spec, [Path("/g/data/xe2/u/troi"), Path("/g/data/xe2/u/my pysilo")])
    lines = script.splitlines()
    assert lines[0] == "#!/bin/bash" and "#PBS -q copyq" in lines and lines[-1] == "echo READY borevitz_lab"
    solve = "-y -q -n borevitz_lab --solver libmamba --override-channels -c conda-forge --strict-channel-priority python=3.11 'zarr>=3'"
    assert f"  /g/data/xe2/u/conda/bin/conda install {solve} || exit 1" in lines and f"  /g/data/xe2/u/conda/bin/conda create {solve} || exit 1" in lines
    assert "if /g/data/xe2/u/conda/bin/conda env list | awk '{print $1}' | grep -qx borevitz_lab; then" in lines
    pip = "pip install -q --no-deps -e /g/data/xe2/u/troi -e '/g/data/xe2/u/my pysilo' || exit 1"
    assert pip in lines and lines.index("conda activate borevitz_lab || exit 1") < lines.index(pip)
    assert "ignored" not in script
    assert "pip install" not in render_environment_script(resources, environment, spec, [])
