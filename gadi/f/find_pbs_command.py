import shutil
from unittest import SkipTest

PBS_BIN = "/opt/pbs/default/bin"


def find_pbs_command(name: str) -> str:
    """The full path of a PBS command (``qsub``, ``qstat``, ``qdel``) on this machine.

    Looks on the path first, then in Gadi's PBS folder, which a
    non-interactive ssh session does not have on its path.

    Parameters
    ----------
    name : str
        The command's name.

    Returns
    -------
    str
        The path to run.

    Raises
    ------
    FileNotFoundError
        When the machine has no such command: it is not a PBS host.
    """
    found = shutil.which(name) or shutil.which(name, path=PBS_BIN)
    if found is None:
        raise FileNotFoundError(f"{name} not found on the path or in {PBS_BIN}: this machine does not run PBS")
    return found


def t():
    """On a PBS host qstat resolves to an executable; a command that is not there raises; elsewhere this is skipped."""
    import os

    try:
        find_pbs_command("no-such-pbs-command")
    except FileNotFoundError as err:
        assert "does not run PBS" in str(err)
    else:
        raise AssertionError("expected FileNotFoundError")
    try:
        path = find_pbs_command("qstat")
    except FileNotFoundError as err:
        raise SkipTest("no PBS on this machine") from err
    assert os.access(path, os.X_OK) and path.endswith("/qstat")
