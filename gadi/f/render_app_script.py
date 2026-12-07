import shlex

from gadi.k.app_environment import AppEnvironment
from gadi.k.pbs_resources import PbsResources


def render_app_script(resources: PbsResources, environment: AppEnvironment) -> str:
    """The PBS job script that serves TerraSim2 on a compute node: the service and the viewer together.

    The job activates the conda environment, starts the service on the
    node's loopback and the viewer on every interface of the node, each
    logging to ``jobs_dir``, and ends as soon as either stops, so a
    crashed half does not keep the other running and charged. The viewer
    forwards ``/api/*`` to the service on the same node, so one forwarded
    port reaches both.

    The viewer runs ``next dev`` with webpack and Next's WebAssembly
    compiler: Gadi's C library is older than Next's native compiler
    needs. The WebAssembly build is the ``@next/swc-wasm-nodejs`` package
    in the viewer's ``node_modules``.

    Parameters
    ----------
    resources : PbsResources
    environment : AppEnvironment

    Returns
    -------
    str
        The script, ending in a newline. Paths are shell-quoted.
    """
    q = shlex.quote
    repo, jobs = environment.repo, environment.jobs_dir
    viewer = repo / "app" / "visualiser"
    exports = []
    if environment.troi_out_dir is not None:
        exports.append(f"export TROI_OUTDIR={q(str(environment.troi_out_dir))}")
    if environment.troi_tmp_dir is not None:
        exports.append(f"export TROI_TMPDIR={q(str(environment.troi_tmp_dir))}")
    lines = [
        "#!/bin/bash",
        *resources.render_directives(),
        f"# Serve TerraSim2 on a compute node: the service on {environment.api_port}, the viewer on {environment.viewer_port}. Stop with qdel.",
        "# Written by gadi.f.render_app_script; edit that, not this.",
        f'eval "$({q(str(environment.conda_exe))} shell.bash hook)"',
        f"conda activate {q(environment.conda_env)}",
        *exports,
        "export NEXT_TELEMETRY_DISABLED=1",
        f"export NEXT_TEST_WASM_DIR={q(str(viewer / 'node_modules' / '@next' / 'swc-wasm-nodejs'))}",
        f"(cd {q(str(repo))} && exec python -m app.api.f.serve {environment.api_port}) > {q(str(jobs / 'api.log'))} 2>&1 &",
        f"(cd {q(str(viewer))} && TERRASIM2_API_URL=http://127.0.0.1:{environment.api_port} exec npx next dev --webpack -H 0.0.0.0 -p {environment.viewer_port}) > {q(str(jobs / 'next.log'))} 2>&1 &",
        "wait -n",
    ]
    return "\n".join(lines) + "\n"


def t():
    """The script carries the directives, activates the environment, starts both halves on their ports with logs in
    the jobs folder, exports the Troi folders only when given, and quotes a path with a space."""
    from pathlib import Path

    resources = PbsResources(project="xe2", storage="gdata/xe2")
    environment = AppEnvironment(repo=Path("/g/data/xe2/u/TerraSim2"), conda_exe=Path("/g/data/xe2/u/conda/bin/conda"), jobs_dir=Path("/g/data/xe2/u/jobs"))
    script = render_app_script(resources, environment)
    lines = script.splitlines()
    assert lines[0] == "#!/bin/bash" and lines[1:11] == resources.render_directives() and script.endswith("wait -n\n")
    assert 'eval "$(/g/data/xe2/u/conda/bin/conda shell.bash hook)"' in lines and "conda activate borevitz_lab" in lines
    assert lines.index("conda activate borevitz_lab") < next(i for i, line in enumerate(lines) if "app.api.f.serve" in line)
    assert "(cd /g/data/xe2/u/TerraSim2 && exec python -m app.api.f.serve 8000) > /g/data/xe2/u/jobs/api.log 2>&1 &" in lines
    assert "(cd /g/data/xe2/u/TerraSim2/app/visualiser && TERRASIM2_API_URL=http://127.0.0.1:8000 exec npx next dev --webpack -H 0.0.0.0 -p 3000) > /g/data/xe2/u/jobs/next.log 2>&1 &" in lines
    assert "TROI_OUTDIR" not in script and "TROI_TMPDIR" not in script
    moved = AppEnvironment(repo=Path("/g/data/xe2/u/my repo"), conda_exe=environment.conda_exe, jobs_dir=environment.jobs_dir, troi_out_dir=Path("/g/data/xe2/u/out"), api_port=8100, viewer_port=3100)
    other = render_app_script(resources, moved)
    assert "export TROI_OUTDIR=/g/data/xe2/u/out" in other.splitlines() and "TROI_TMPDIR" not in other
    assert "cd '/g/data/xe2/u/my repo' &&" in other and "serve 8100)" in other and "-p 3100)" in other and "TERRASIM2_API_URL=http://127.0.0.1:8100" in other
