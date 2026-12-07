import subprocess
from pathlib import Path


def read_git_commit(folder: Path) -> str | None:
    """The commit a checkout is at, with ``+changes`` when tracked files differ from it.

    Parameters
    ----------
    folder : Path
        Anywhere inside the checkout.

    Returns
    -------
    str or None
        The full hash, with ``+changes`` appended when the working tree
        has uncommitted changes to tracked files; None when ``folder`` is
        not in a git checkout or git is not installed.
    """
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=folder, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{commit}+changes" if dirty else commit


def t():
    """This checkout gives a 40-character hash, perhaps marked as changed; a folder outside any checkout gives None."""
    import tempfile

    commit = read_git_commit(Path(__file__).resolve().parent)
    assert commit is not None and len(commit.removesuffix("+changes")) == 40
    assert read_git_commit(Path(tempfile.mkdtemp())) is None
