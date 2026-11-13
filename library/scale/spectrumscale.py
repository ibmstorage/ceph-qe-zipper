"""spectrumscale verbs documented by the installation toolkit. No shell strings."""

from __future__ import annotations

from collections.abc import Iterable

from constants.defaults import NSD_USAGES, PROTOCOLS, ROLE_FLAGS, NodeRole
from helpers.ssh import CommandRunner
from library.scale.exceptions import UnsupportedScaleCommand


def _invoke(runner: CommandRunner, host: str, argv: list[str]) -> str:
    if not argv or argv[0] != "spectrumscale":
        raise UnsupportedScaleCommand(" ".join(argv))
    return runner.run(host, argv)


class SpectrumScale:
    """One method per supported verb. Unknown values raise before SSH."""

    def __init__(self, runner: CommandRunner, host: str) -> None:
        self._runner = runner
        self._host = host

    def setup(self, server: str, *, storesecret: bool = True) -> str:
        if not server:
            raise UnsupportedScaleCommand("setup requires -s")
        argv = ["spectrumscale", "setup", "-s", server]
        if storesecret:
            argv.append("--storesecret")
        return _invoke(self._runner, self._host, argv)

    def node_add(self, name: str, roles: Iterable[NodeRole] = ()) -> str:
        if not name:
            raise UnsupportedScaleCommand("node add requires a node name")
        role_list = tuple(roles)
        for role in role_list:
            if not isinstance(role, NodeRole):
                raise UnsupportedScaleCommand(f"unsupported node role {role!r}")
        argv = ["spectrumscale", "node", "add", name]
        selected = set(role_list)
        for role, flag in ROLE_FLAGS:
            if role in selected:
                argv.append(flag)
        return _invoke(self._runner, self._host, argv)

    def node_list(self) -> str:
        return _invoke(self._runner, self._host, ["spectrumscale", "node", "list"])

    def config_protocols(
        self,
        *,
        export_ips: list[str] | None = None,
        filesystem: str | None = None,
        mount: str | None = None,
    ) -> str:
        argv = ["spectrumscale", "config", "protocols"]
        if export_ips:
            if any(not ip for ip in export_ips):
                raise UnsupportedScaleCommand("CES address list contains an empty address")
            argv.extend(["-e", ",".join(export_ips)])
        if filesystem:
            argv.extend(["-f", filesystem])
        if mount:
            argv.extend(["-m", mount])
        if len(argv) == 3:
            raise UnsupportedScaleCommand("config protocols requires -e, -f, or -m")
        return _invoke(self._runner, self._host, argv)

    def config_gpfs(self, cluster_name: str) -> str:
        if not cluster_name:
            raise UnsupportedScaleCommand("config gpfs requires -c")
        return _invoke(
            self._runner,
            self._host,
            ["spectrumscale", "config", "gpfs", "-c", cluster_name],
        )

    def config_gpfs_list(self) -> str:
        return _invoke(self._runner, self._host, ["spectrumscale", "config", "gpfs", "--list"])

    def config_perfmon(self) -> str:
        """Toolkit guide sets the collector on. 'off' is not offered."""
        return _invoke(
            self._runner,
            self._host,
            ["spectrumscale", "config", "perfmon", "-r", "on"],
        )

    def nsd_add(
        self,
        *,
        primary: str,
        device: str,
        filesystem: str,
        failure_group: int,
        usage: str = "dataAndMetadata",
        secondary: str = "",
    ) -> str:
        if usage not in NSD_USAGES:
            raise UnsupportedScaleCommand(f"unsupported NSD usage {usage!r}")
        if not primary or not device or not filesystem:
            raise UnsupportedScaleCommand("nsd add requires primary, device, and filesystem")
        if failure_group < 1:
            raise UnsupportedScaleCommand("nsd add failure group must be >= 1")
        argv = ["spectrumscale", "nsd", "add", "-p", primary]
        if secondary:
            argv.extend(["-s", secondary])
        argv.extend(["-u", usage, "-fs", filesystem, "-fg", str(failure_group), device])
        return _invoke(self._runner, self._host, argv)

    def nsd_list(self) -> str:
        return _invoke(self._runner, self._host, ["spectrumscale", "nsd", "list"])

    def filesystem_list(self) -> str:
        return _invoke(self._runner, self._host, ["spectrumscale", "filesystem", "list"])

    def enable(self, protocol: str) -> str:
        if protocol not in PROTOCOLS:
            raise UnsupportedScaleCommand(f"enable {protocol}")
        return _invoke(self._runner, self._host, ["spectrumscale", "enable", protocol])

    def callhome_disable(self) -> str:
        return _invoke(self._runner, self._host, ["spectrumscale", "callhome", "disable"])

    def install(self, *, precheck: bool = False) -> str:
        argv = ["spectrumscale", "install"]
        if precheck:
            argv.append("--precheck")
        return _invoke(self._runner, self._host, argv)

    def deploy(self, *, precheck: bool = False) -> str:
        argv = ["spectrumscale", "deploy"]
        if precheck:
            argv.append("--precheck")
        return _invoke(self._runner, self._host, argv)
