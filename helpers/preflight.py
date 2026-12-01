"""Deploy plan and fail-fast checks before IBM Cloud creates."""

from __future__ import annotations

import logging
from pathlib import Path

from framework.context.installer import local_installer_file
from framework.context.models import EnvContext
from library.ibmcloud.provider import CloudProvider
from library.ibmcloud.ssh_keys import ibm_ssh_key_names
from library.ibmcloud.types import CloudIds

logger = logging.getLogger(__name__)


def log_deploy_plan(env: EnvContext, cluster_id: str, *, dry_run: bool) -> None:
    """Print what this deploy will create before any cloud mutation."""
    spec = env.clusters[cluster_id]
    client_count = sum(client.count for client in env.clients.values())
    logger.info("=== Deploy plan env=%s dry_run=%s ===", env.env_name, dry_run)
    logger.info(
        "Cluster %s: %s Scale node(s), %s client VSI(s), %s CES reserved IP(s)",
        cluster_id,
        len(spec.nodes),
        client_count,
        spec.ces.address_count,
    )
    for node in spec.nodes:
        roles = ",".join(role.value for role in node.roles)
        vols = len(node.volumes)
        logger.info(
            "  scale node %s profile=%s roles=[%s] data_volumes=%s",
            node.id,
            node.instance_profile or "bx2-8x32",
            roles,
            vols,
        )
    for client_id, client in env.clients.items():
        logger.info(
            "  client %s count=%s protocols=%s",
            client_id,
            client.count,
            ",".join(client.protocols) or "(none)",
        )
    package = spec.installer
    logger.info(
        "Installer source=%s location=%s filename=%s edition=%s build=%s",
        package.source,
        package.location or "(unset)",
        package.filename or "(unset)",
        package.edition,
        package.build,
    )
    ibm = spec.resolved.get("ibm_cloud")
    ocp = spec.resolved.get("ocpvirt")
    if spec.infra == "ocpvirt" and isinstance(ocp, dict):
        logger.info(
            "OCP Virt server=%s namespace=%s network=%s storage_class=%s profile=%s",
            ocp.get("server"),
            ocp.get("namespace"),
            ocp.get("network"),
            ocp.get("storage_class"),
            ocp.get("profile") or "o1.large",
        )
        logger.info("OCP Virt image_name=%s", ocp.get("image_name"))
    elif isinstance(ibm, dict):
        logger.info(
            "IBM Cloud region=%s vpc=%s subnet=%s sg=%s resource_group=%s",
            ibm.get("region"),
            ibm.get("vpc_name"),
            ibm.get("subnet_name"),
            ibm.get("security_group"),
            ibm.get("resource_group"),
        )
        try:
            logger.info("IBM Cloud SSH keys at create: %s", ", ".join(ibm_ssh_key_names(ibm)))
        except ValueError as exc:
            logger.warning("IBM Cloud SSH keys: %s", exc)
    os_cfg = spec.resolved.get("os")
    if isinstance(os_cfg, dict) and spec.infra != "ocpvirt":
        image_rg = os_cfg.get("image_resource_group") or ""
        if not image_rg and isinstance(ibm, dict):
            image_rg = str(ibm.get("resource_group") or "")
        logger.info("Guest image=%s (resource_group=%s)", os_cfg.get("image_name"), image_rg)


def preflight_before_provision(
    env: EnvContext,
    cluster_id: str,
    provider: CloudProvider,
    *,
    dry_run: bool,
    ssh_private_key: str,
) -> CloudIds:
    """Validate installer/SSH paths and resolve cloud IDs before creating nodes."""
    log_deploy_plan(env, cluster_id, dry_run=dry_run)
    spec = env.clusters[cluster_id]
    package = spec.installer
    if package.source == "local" and not dry_run:
        path = local_installer_file(package)
        logger.info("Preflight: local installer OK (%s)", path)
    elif package.source == "local" and dry_run and package.location:
        logger.info(
            "Preflight: local installer path %s (dry-run; not required to exist)", package.location
        )

    if not dry_run:
        key_path = Path(ssh_private_key or "~/.ssh/id_rsa").expanduser()
        if not key_path.is_file():
            raise FileNotFoundError(
                f"SSH private key not found: {key_path}. "
                "Set ssh_private_key in credentials.yaml or --ssh-private-key."
            )
        logger.info("Preflight: SSH private key OK (%s)", key_path)

    if spec.infra == "ocpvirt":
        logger.info("Preflight: resolving OCP Virt namespace, image, and network...")
    else:
        logger.info("Preflight: resolving IBM Cloud VPC, subnet, SG, image, and SSH keys...")
    cloud = provider.lookup()
    logger.info(
        "Preflight OK: zone=%s image_id=%s ssh_key_ids=%s vpc_id=%s subnet_id=%s",
        cloud.zone,
        cloud.image_id,
        len(cloud.ssh_key_ids),
        cloud.vpc_id,
        cloud.subnet_id,
    )
    return cloud
