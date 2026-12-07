def build_tunnel_command(host: str, ports: list[int], user: str | None = None, login_host: str = "gadi.nci.org.au") -> list[str]:
    """The ssh command that forwards local ports to a compute node through a Gadi login node.

    Run on the laptop. Each port is forwarded to the same port on the
    compute node; the login node makes the connection, so what listens
    there must be bound to the node's own address, not only its loopback.
    ``-N`` opens no shell: the command sits until interrupted.

    Parameters
    ----------
    host : str
        The compute node, as ``JobStatus.host`` gives it.
    ports : list of int, dimensionless
        The ports to forward, each to itself.
    user : str, optional
        The NCI username. Without it ssh uses its own configuration.
    login_host : str
        The login address.

    Returns
    -------
    list of str
        The argument list, ready for ``subprocess`` or to be joined and pasted.
    """
    if not host or not ports:
        raise ValueError("a host and at least one port are needed")
    command = ["ssh", "-N"]
    for port in ports:
        command += ["-L", f"{port}:{host}:{port}"]
    return command + [f"{user}@{login_host}" if user else login_host]


def t():
    """One -L per port to the same port on the node, the user in front of the login host when given."""
    assert build_tunnel_command("gadi-cpu-clx-0540", [3000], "ab1234") == ["ssh", "-N", "-L", "3000:gadi-cpu-clx-0540:3000", "ab1234@gadi.nci.org.au"]
    assert build_tunnel_command("n1", [3000, 8000], login_host="gadi") == ["ssh", "-N", "-L", "3000:n1:3000", "-L", "8000:n1:8000", "gadi"]
    for bad in (dict(host="", ports=[3000]), dict(host="n1", ports=[])):
        try:
            build_tunnel_command(**bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad}")
