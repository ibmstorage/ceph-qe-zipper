"""spectrumscale verbs documented by the installation toolkit. No shell strings."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from constants.defaults import NSD_USAGES, PROTOCOLS, ROLE_FLAGS, NodeRole
from helpers.ssh import CommandRunner
from library.scale.exceptions import UnsupportedScaleCommand

logger = logging.getLogger(__name__)


class SpectrumScale:
    """One method per supported verb. Unknown values raise before SSH.

    Pass ``binary`` as the absolute path from ``resolve_spectrumscale`` so each
    SSH invoke works without a prior PATH export (sessions are independent).
    """

    def __init__(
        self,
        runner: CommandRunner,
        host: str,
        *,
        binary: str = "spectrumscale",
    ) -> None:
        if not binary:
            raise UnsupportedScaleCommand("spectrumscale binary path is required")
        self._runner = runner
        self._host = host
        self._binary = binary

    def _invoke(self, parts: list[str]) -> str:
        argv = [self._binary, *parts]
        return self._runner.run(self._host, argv)

    def setup(self, server: str, *, storesecret: bool = True) -> str:
        if not server:
            raise UnsupportedScaleCommand("setup requires -s")
        parts = ["setup", "-s", server]
        if storesecret:
            parts.append("--storesecret")
        return self._invoke(parts)

    def node_add(self, name: str, roles: Iterable[NodeRole] = ()) -> str:
        if not name:
            raise UnsupportedScaleCommand("node add requires a node name")
        role_list = tuple(roles)
        for role in role_list:
            if not isinstance(role, NodeRole):
                raise UnsupportedScaleCommand(f"unsupported node role {role!r}")
        parts = ["node", "add", name]
        selected = set(role_list)
        for role, flag in ROLE_FLAGS:
            if role in selected:
                parts.append(flag)
        return self._invoke(parts)

    def node_list(self) -> str:
        return self._invoke(["node", "list"])

    def config_protocols(
        self,
        *,
        export_ips: list[str] | None = None,
        filesystem: str | None = None,
        mount: str | None = None,
    ) -> str:
        parts = ["config", "protocols"]
        if export_ips:
            if any(not ip for ip in export_ips):
                raise UnsupportedScaleCommand("CES address list contains an empty address")
            parts.extend(["-e", ",".join(export_ips)])
        if filesystem:
            parts.extend(["-f", filesystem])
        if mount:
            parts.extend(["-m", mount])
        if len(parts) == 2:
            raise UnsupportedScaleCommand("config protocols requires -e, -f, or -m")
        return self._invoke(parts)

    def config_gpfs(self, cluster_name: str) -> str:
        if not cluster_name:
            raise UnsupportedScaleCommand("config gpfs requires -c")
        return self._invoke(["config", "gpfs", "-c", cluster_name])

    def config_gpfs_list(self) -> str:
        return self._invoke(["config", "gpfs", "--list"])

    def config_perfmon(self) -> str:
        """Toolkit guide sets the collector on. 'off' is not offered."""
        return self._invoke(["config", "perfmon", "-r", "on"])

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
        parts = ["nsd", "add", "-p", primary]
        if secondary:
            parts.extend(["-s", secondary])
        parts.extend(["-u", usage, "-fs", filesystem, "-fg", str(failure_group), device])
        try:
            return self._invoke(parts)
        except RuntimeError as exc:
            # Continue-deploy without --fresh: toolkit definition already has the NSD.
            if "NSD already exists for device" in str(exc):
                logger.info(
                    "NSD already present for %s on %s; skipping nsd add",
                    device,
                    primary,
                )
                return str(exc)
            raise

    def nsd_list(self) -> str:
        return self._invoke(["nsd", "list"])

    def filesystem_list(self) -> str:
        return self._invoke(["filesystem", "list"])

    def enable(self, protocol: str) -> str:
        if protocol not in PROTOCOLS:
            raise UnsupportedScaleCommand(f"enable {protocol}")
        return self._invoke(["enable", protocol])

    def callhome_disable(self) -> str:
        return self._invoke(["callhome", "disable"])

    def install(self, *, precheck: bool = False) -> str:
        parts = ["install"]
        if precheck:
            parts.append("--precheck")
        return self._invoke(parts)

    def deploy(self, *, precheck: bool = False) -> str:
        parts = ["deploy"]
        if precheck:
            parts.append("--precheck")
        return self._invoke(parts)
