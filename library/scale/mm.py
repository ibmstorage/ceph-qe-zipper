"""Documented mm* queries and CES administration. Script-only edits are not methods."""

from __future__ import annotations

from constants.defaults import PROTOCOLS
from helpers.ssh import CommandRunner
from library.scale.exceptions import UnsupportedScaleCommand


def _invoke(runner: CommandRunner, host: str, argv: list[str], binary: str) -> str:
    if not argv or argv[0] != binary:
        raise UnsupportedScaleCommand(" ".join(argv))
    return runner.run(host, argv)


class MmGetCluster:
    """Cluster membership query. Prefer ``mmlscluster`` on Scale 6.x (see paths)."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mmlscluster",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mmlscluster"

    def query(self) -> str:
        return _invoke(self._runner, self._host, [self._binary], self._binary)


class MmChfs:
    """Change filesystem attributes (``mmchfs``). Absolute binary path recommended."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mmchfs",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mmchfs"

    def set_replicas(self, filesystem: str, *, data: int, metadata: int) -> str:
        if not filesystem:
            raise UnsupportedScaleCommand("mmchfs requires a filesystem name")
        if data not in (1, 2, 3) or metadata not in (1, 2, 3):
            raise UnsupportedScaleCommand(
                f"mmchfs replicas must be 1..3 (data={data}, metadata={metadata})"
            )
        return _invoke(
            self._runner,
            self._host,
            [self._binary, filesystem, "-r", str(data), "-m", str(metadata)],
            self._binary,
        )


class MmRestripeFs:
    """Restripe filesystem to match default replication (``mmrestripefs -R``)."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mmrestripefs",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mmrestripefs"

    def apply_replication(self, filesystem: str) -> str:
        if not filesystem:
            raise UnsupportedScaleCommand("mmrestripefs requires a filesystem name")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, filesystem, "-R"],
            self._binary,
        )


class MmLsFs:
    """Query filesystem attributes (``mmlsfs``)."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mmlsfs",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mmlsfs"

    def show_replicas(self, filesystem: str) -> str:
        if not filesystem:
            raise UnsupportedScaleCommand("mmlsfs requires a filesystem name")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, filesystem, "-r", "-R", "-m", "-M"],
            self._binary,
        )


class MmCes:
    """CES service list/enable/disable. Prefer an absolute ``binary`` after install."""

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "mmces",
    ) -> None:
        self._runner = runner
        self._host = host
        self._binary = binary or "mmces"

    def service(self, action: str, protocol: str = "", *, all_nodes: bool = False) -> str:
        if action not in {"list", "enable", "disable"}:
            raise UnsupportedScaleCommand(f"mmces service {action}")
        argv = [self._binary, "service", action]
        if action == "list":
            if protocol:
                raise UnsupportedScaleCommand("mmces service list takes no protocol")
            if all_nodes:
                argv.append("-a")
            return _invoke(self._runner, self._host, argv, self._binary)
        if protocol not in PROTOCOLS:
            raise UnsupportedScaleCommand(f"mmces service {action} {protocol}")
        # Scale CLI tokens are NFS|SMB|S3 (uppercase).
        argv.append(protocol.upper())
        return _invoke(self._runner, self._host, argv, self._binary)

    def address_list(self) -> str:
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "address", "list"],
            self._binary,
        )

    def address_move(self, ces_ip: str, *, ces_node: str) -> str:
        if not ces_ip or not ces_node:
            raise UnsupportedScaleCommand("mmces address move requires --ces-ip and --ces-node")
        return _invoke(
            self._runner,
            self._host,
            [
                self._binary,
                "address",
                "move",
                "--ces-ip",
                ces_ip,
                "--ces-node",
                ces_node,
            ],
            self._binary,
        )

    def address_policy(self, policy: str) -> str:
        allowed = {"even-coverage", "balanced-load", "node-affinity", "none"}
        if policy not in allowed:
            raise UnsupportedScaleCommand(f"mmces address policy {policy}")
        return _invoke(
            self._runner,
            self._host,
            [self._binary, "address", "policy", policy],
            self._binary,
        )


class MmNfs:
    def __init__(self, runner: CommandRunner, host: str) -> None:
        self._runner = runner
        self._host = host

    def export(self, action: str, path: str = "", client_spec: str = "") -> str:
        if action not in {"list", "add", "remove"}:
            raise UnsupportedScaleCommand(f"mmnfs export {action}")
        argv = ["mmnfs", "export", action]
        if action == "list":
            if path or client_spec:
                raise UnsupportedScaleCommand("mmnfs export list takes no path")
            return _invoke(self._runner, self._host, argv, "mmnfs")
        if not path.startswith("/"):
            raise UnsupportedScaleCommand("mmnfs export add/remove requires an absolute path")
        argv.append(path)
        if action == "add" and client_spec:
            argv.extend(["-c", client_spec])
        return _invoke(self._runner, self._host, argv, "mmnfs")


class MmUserAuth:
    def __init__(self, runner: CommandRunner, host: str) -> None:
        self._runner = runner
        self._host = host

    def service_list(self) -> str:
        return _invoke(
            self._runner,
            self._host,
            ["mmuserauth", "service", "list"],
            "mmuserauth",
        )

    def service_create(self, *, data_access_method: str, auth_type: str) -> str:
        if data_access_method != "file" or auth_type != "userdefined":
            raise UnsupportedScaleCommand(
                f"mmuserauth service create {data_access_method} {auth_type}"
            )
        return _invoke(
            self._runner,
            self._host,
            [
                "mmuserauth",
                "service",
                "create",
                "--data-access-method",
                "file",
                "--type",
                "userdefined",
            ],
            "mmuserauth",
        )
