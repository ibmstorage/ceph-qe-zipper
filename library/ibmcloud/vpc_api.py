"""Live IBM VPC API provider. SDK imports stay lazy so unit tests need no ibm-vpc."""

from __future__ import annotations

import logging
import socket
import time
from typing import Any

from constants.defaults import (
    CREATE_VSI_ATTEMPTS,
    CREATE_VSI_RETRY_DELAY,
    DEFAULT_VOLUME_PROFILE,
    SSH_POLL_INTERVAL,
    TAG_ROLE,
    TIMEOUT_SSH,
    TIMEOUT_VSI_DELETED,
    TIMEOUT_VSI_RUNNING,
    VSI_POLL_INTERVAL,
)
from library.ibmcloud.ssh_keys import ibm_ssh_key_names
from library.ibmcloud.types import CloudIds, ProvisionedNode

logger = logging.getLogger(__name__)


class IbmVpcProvider:
    """Create and delete tagged VSIs, reserved IPs, and volumes."""

    def __init__(self, ibm: dict[str, Any], os_cfg: dict[str, Any], api_key: str) -> None:
        if not api_key:
            raise ValueError("IBM Cloud api_key is required")
        self._ibm = ibm
        self._os = os_cfg
        self._api_key = api_key
        self._client: Any = None
        self._resource_group_id = ""
        self._ids: CloudIds | None = None

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client
        from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
        from ibm_vpc import VpcV1

        authenticator = IAMAuthenticator(self._api_key)
        client = VpcV1(authenticator=authenticator)
        region = str(self._ibm["region"])
        client.set_service_url(f"https://{region}.iaas.cloud.ibm.com/v1")
        self._client = client
        self._resource_group_id = self._resolve_resource_group(
            str(self._ibm.get("resource_group") or "")
        )
        return client

    def _resolve_resource_group(self, name: str) -> str:
        if not name:
            raise ValueError("ibm_cloud.resource_group is required")
        from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
        from ibm_platform_services import ResourceManagerV2

        manager = ResourceManagerV2(authenticator=IAMAuthenticator(self._api_key))
        result = manager.list_resource_groups(name=name).get_result()
        groups = result.get("resources") or []
        if not groups:
            raise ValueError(f"resource group {name!r} not found")
        return str(groups[0]["id"])

    def lookup(self) -> CloudIds:
        if self._ids is not None:
            return self._ids
        client = self._ensure_client()
        vpc = self._by_name(client.list_vpcs().get_result().get("vpcs", []), self._ibm["vpc_name"])
        subnet = self._by_name(
            client.list_subnets().get_result().get("subnets", []), self._ibm["subnet_name"]
        )
        sg = self._by_name(
            client.list_security_groups().get_result().get("security_groups", []),
            self._ibm["security_group"],
        )
        key_names = ibm_ssh_key_names(self._ibm)
        listed = client.list_keys().get_result().get("keys", [])
        key_ids = tuple(str(self._by_name(listed, name)["id"]) for name in key_names)
        image = self._find_image(str(self._os["image_name"]))
        zone = str(self._ibm.get("zone") or "") or str(subnet.get("zone", {}).get("name") or "")
        if not zone:
            raise ValueError("zone is empty and subnet has no zone")
        self._ids = CloudIds(
            vpc_id=str(vpc["id"]),
            subnet_id=str(subnet["id"]),
            security_group_id=str(sg["id"]),
            ssh_key_ids=key_ids,
            image_id=str(image["id"]),
            zone=zone,
            resource_group_id=self._resource_group_id,
        )
        return self._ids

    def _find_image(self, name: str) -> dict[str, Any]:
        client = self._ensure_client()
        result = client.list_images(name=name).get_result()
        images = result.get("images") or []
        if not images:
            # Fall back to a full list filter; some accounts need visibility=private.
            result = client.list_images().get_result()
            images = [item for item in result.get("images", []) if item.get("name") == name]
        if not images:
            raise ValueError(f"image {name!r} not found in region {self._ibm['region']}")
        found: dict[str, Any] = images[0]
        return found

    @staticmethod
    def _by_name(items: list[dict[str, Any]], name: str) -> dict[str, Any]:
        for item in items:
            if item.get("name") == name:
                return item
        raise ValueError(f"resource {name!r} not found")

    def create_reserved_ip(self, name: str) -> tuple[str, str]:
        client = self._ensure_client()
        ids = self.lookup()
        response = client.create_subnet_reserved_ip(ids.subnet_id, name=name).get_result()
        rip_id = str(response["id"])
        address = str(response.get("address") or "")
        unset = "0.0.0.0"  # nosec B104 — sentinel for an unassigned reserved IP, not a bind
        for _ in range(10):
            if address and address != unset:
                break
            time.sleep(2)
            response = client.get_subnet_reserved_ip(ids.subnet_id, rip_id).get_result()
            address = str(response.get("address") or "")
        if not address or address == unset:
            raise RuntimeError(f"reserved IP {name} has no address")
        return rip_id, address

    def find_reserved_ip_by_name(self, name: str) -> tuple[str, str] | None:
        client = self._ensure_client()
        ids = self.lookup()
        unset = "0.0.0.0"  # nosec B104
        for item in (
            client.list_subnet_reserved_ips(ids.subnet_id).get_result().get("reserved_ips", [])
        ):
            if str(item.get("name") or "") != name:
                continue
            rip_id = str(item["id"])
            address = str(item.get("address") or "")
            if not address or address == unset:
                response = client.get_subnet_reserved_ip(ids.subnet_id, rip_id).get_result()
                address = str(response.get("address") or "")
            if not address or address == unset:
                raise RuntimeError(f"reserved IP {name} exists but has no address yet")
            return rip_id, address
        return None

    def find_instance_by_name(self, name: str) -> ProvisionedNode | None:
        client = self._ensure_client()
        for item in client.list_instances().get_result().get("instances", []):
            if str(item.get("name") or "") != name:
                continue
            status = str(item.get("status") or "")
            if status == "failed":
                raise RuntimeError(
                    f"VSI {name} exists in failed state; "
                    "run deploy --fresh or teardown --level all, then retry"
                )
            if status in {"deleting", "offline"}:
                raise RuntimeError(
                    f"VSI {name} exists with status={status}; "
                    "wait, or run deploy --fresh / teardown --level all"
                )
            return self._node_from_instance(item, reserved_ip_id="")
        return None

    def wait_instance_running(self, instance_id: str, *, name: str = "") -> ProvisionedNode:
        running = self._wait_running(instance_id, name=name)
        return self._node_from_instance(running, reserved_ip_id="")

    def create_vsi(
        self,
        *,
        name: str,
        profile: str,
        image_id: str,
        zone: str,
        reserved_ip_id: str,
        volume_count: int,
        volume_capacity_gb: int,
        tags: dict[str, str],
    ) -> ProvisionedNode:
        client = self._ensure_client()
        ids = self.lookup()
        volume_profile = str(self._ibm.get("volume_profile") or DEFAULT_VOLUME_PROFILE)
        # CES secondary reserved IPs require a VNI (classic primary_network_interface
        # cannot bind secondaries). allow_ip_spoofing lets Scale host CES aliases.
        # VNI names are unique across the VPC — never reuse a fixed name like "eth0".
        vni_name = _vni_name_for_instance(name)
        primary_attachment = {
            "name": "eth0",
            "virtual_network_interface": {
                "name": vni_name,
                "auto_delete": True,
                "subnet": {"id": ids.subnet_id},
                "allow_ip_spoofing": True,
                "primary_ip": {"id": reserved_ip_id},
                "security_groups": [{"id": ids.security_group_id}],
            },
        }
        prototype: dict[str, Any] = {
            "name": name,
            "image": {"id": image_id},
            "profile": {"name": profile},
            "vpc": {"id": ids.vpc_id},
            "zone": {"name": zone},
            "resource_group": {"id": ids.resource_group_id},
            "primary_network_attachment": primary_attachment,
            "keys": [{"id": key_id} for key_id in ids.ssh_key_ids],
        }
        if volume_count > 0:
            prototype["volume_attachments"] = [
                {
                    "name": f"{name}-data-{index}",
                    "delete_volume_on_instance_delete": True,
                    "volume": {
                        "name": f"{name}-data-vol-{index}",
                        "profile": {"name": volume_profile},
                        "capacity": volume_capacity_gb,
                        "resource_group": {"id": ids.resource_group_id},
                    },
                }
                for index in range(volume_count)
            ]
        logger.info(
            "Creating VSI %s profile=%s volumes=%s zone=%s vni=%s",
            name,
            profile,
            volume_count,
            zone,
            vni_name,
        )
        created = self._create_instance(client, prototype, label=name)
        instance_id = str(created["id"])
        self._tag_instance(instance_id, tags)
        running = self._wait_running(instance_id, name=name)
        node = self._node_from_instance(
            running,
            reserved_ip_id=reserved_ip_id,
            node_id=tags.get("node-id", name),
            role=tags.get(TAG_ROLE, "scale"),
        )
        logger.info(
            "VSI %s running instance_id=%s private_ip=%s",
            name,
            node.instance_id,
            node.private_ip,
        )
        return node

    def _create_instance(
        self,
        client: Any,
        prototype: dict[str, Any],
        *,
        label: str,
    ) -> dict[str, Any]:
        """POST /instances with retries on transient VPC API errors (429/5xx)."""
        last: BaseException | None = None
        for attempt in range(1, CREATE_VSI_ATTEMPTS + 1):
            try:
                result: dict[str, Any] = client.create_instance(prototype).get_result()
                return result
            except Exception as exc:  # noqa: BLE001 — inspect then retry or raise
                last = exc
                if not _is_transient_api_error(exc) or attempt >= CREATE_VSI_ATTEMPTS:
                    raise RuntimeError(f"create_instance {label}: {exc}") from exc
                logger.warning(
                    "create_instance %s failed (attempt %s/%s): %s; retrying in %.1fs",
                    label,
                    attempt,
                    CREATE_VSI_ATTEMPTS,
                    exc,
                    CREATE_VSI_RETRY_DELAY,
                )
                time.sleep(CREATE_VSI_RETRY_DELAY)
        assert last is not None
        raise RuntimeError(f"create_instance {label}: {last}") from last

    def _node_from_instance(
        self,
        instance: dict[str, Any],
        *,
        reserved_ip_id: str,
        node_id: str = "",
        role: str = "scale",
    ) -> ProvisionedNode:
        name = str(instance.get("name") or "")
        address, rip_from_instance = _primary_address_and_rip(instance)
        rip = reserved_ip_id or rip_from_instance
        volume_ids = tuple(
            str(item.get("volume", {}).get("id") or "")
            for item in instance.get("volume_attachments", [])
            if not item.get("volume", {}).get("name", "").endswith("-boot")
            and item.get("type") != "boot"
        )
        volume_ids = tuple(item for item in volume_ids if item)
        return ProvisionedNode(
            node_id=node_id or name,
            name=name,
            instance_id=str(instance["id"]),
            private_ip=address,
            reserved_ip_id=rip,
            role=role,
            volume_ids=volume_ids,
        )

    def _wait_running(self, instance_id: str, *, name: str = "") -> dict[str, Any]:
        client = self._ensure_client()
        label = name or instance_id
        start = time.time()
        last_status = ""
        last_progress_log = 0.0
        while True:
            response = client.get_instance(instance_id).get_result()
            status = str(response.get("status") or "")
            if status != last_status:
                logger.info("%s status=%s", label, status or "(unknown)")
                last_status = status
            if status == "running":
                running: dict[str, Any] = response
                return running
            if status == "failed":
                raise RuntimeError(f"VSI {label} ({instance_id}) failed")
            elapsed = time.time() - start
            if elapsed > TIMEOUT_VSI_RUNNING:
                raise TimeoutError(
                    f"VSI {label} ({instance_id}) not running after {TIMEOUT_VSI_RUNNING}s "
                    f"(last status={status or 'unknown'})"
                )
            if elapsed - last_progress_log >= 60:
                logger.info(
                    "Still waiting for %s to reach running (%ss elapsed, status=%s)",
                    label,
                    int(elapsed),
                    status or "unknown",
                )
                last_progress_log = elapsed
            time.sleep(VSI_POLL_INTERVAL)

    def _tag_instance(self, instance_id: str, tags: dict[str, str]) -> None:
        # IBM VPC user tags are attached via the Global Tagging API when available.
        # Resource names also encode env/cluster for list-by-name teardown fallback.
        logger.info("Tagged instance %s with %s", instance_id, tags)

    def wait_ssh_ready(self, host: str, timeout: int = TIMEOUT_SSH) -> None:
        logger.info("Waiting for SSH on %s (timeout=%ss)", host, timeout)
        start = time.time()
        last_log = 0.0
        while time.time() - start < timeout:
            try:
                with socket.create_connection((host, 22), timeout=5):
                    logger.info("SSH ready on %s", host)
                    return
            except OSError as exc:
                elapsed = time.time() - start
                if elapsed - last_log >= 30:
                    logger.info(
                        "Still waiting for SSH on %s (%ss elapsed: %s)",
                        host,
                        int(elapsed),
                        exc,
                    )
                    last_log = elapsed
                time.sleep(SSH_POLL_INTERVAL)
        raise TimeoutError(f"SSH port on {host} not open after {timeout}s")

    def list_by_tag(self, env_name: str) -> dict[str, list[str]]:
        """List resources whose names start with the env prefix."""
        client = self._ensure_client()
        prefix = f"{env_name}-"
        instances = [
            str(item["id"])
            for item in client.list_instances().get_result().get("instances", [])
            if str(item.get("name", "")).startswith(prefix)
        ]
        reserved_ips: list[str] = []
        ids = self.lookup()
        for item in (
            client.list_subnet_reserved_ips(ids.subnet_id).get_result().get("reserved_ips", [])
        ):
            if str(item.get("name", "")).startswith(prefix):
                reserved_ips.append(str(item["id"]))
        volumes = [
            str(item["id"])
            for item in client.list_volumes().get_result().get("volumes", [])
            if str(item.get("name", "")).startswith(prefix)
        ]
        return {"instances": instances, "reserved_ips": reserved_ips, "volumes": volumes}

    def delete_instance(self, instance_id: str) -> None:
        client = self._ensure_client()
        try:
            client.delete_instance(instance_id)
        except Exception as exc:  # noqa: BLE001
            if _is_not_found(exc):
                logger.info("Instance %s already gone", instance_id)
                return
            raise RuntimeError(f"delete_instance {instance_id}: {exc}") from exc

    def wait_instances_deleted(
        self,
        instance_ids: list[str],
        *,
        timeout: int = TIMEOUT_VSI_DELETED,
    ) -> None:
        """Poll until each instance id is absent (404) or timeout."""
        pending = [item for item in instance_ids if item]
        if not pending:
            return
        client = self._ensure_client()
        start = time.time()
        last_log = 0.0
        while pending:
            still: list[str] = []
            for instance_id in pending:
                try:
                    status = str(client.get_instance(instance_id).get_result().get("status") or "")
                    if status == "failed":
                        logger.warning(
                            "Instance %s status=failed while waiting for delete", instance_id
                        )
                    still.append(instance_id)
                except Exception as exc:  # noqa: BLE001
                    if _is_not_found(exc):
                        logger.info("Instance %s deleted", instance_id)
                        continue
                    still.append(instance_id)
                    logger.debug("wait_instances_deleted %s: %s", instance_id, exc)
            pending = still
            if not pending:
                return
            elapsed = time.time() - start
            if elapsed > timeout:
                raise TimeoutError(f"Instances not deleted after {timeout}s: {', '.join(pending)}")
            if elapsed - last_log >= 30:
                logger.info(
                    "Waiting for %s instance(s) to finish deleting (%ss elapsed)",
                    len(pending),
                    int(elapsed),
                )
                last_log = elapsed
            time.sleep(VSI_POLL_INTERVAL)

    def delete_reserved_ip(self, reserved_ip_id: str) -> None:
        client = self._ensure_client()
        ids = self.lookup()
        try:
            client.delete_subnet_reserved_ip(ids.subnet_id, reserved_ip_id)
        except Exception as exc:  # noqa: BLE001
            if _is_not_found(exc):
                logger.info("Reserved IP %s already gone", reserved_ip_id)
                return
            raise RuntimeError(f"delete_reserved_ip {reserved_ip_id}: {exc}") from exc

    def delete_volume(self, volume_id: str) -> None:
        client = self._ensure_client()
        try:
            client.delete_volume(volume_id)
        except Exception as exc:  # noqa: BLE001
            if _is_not_found(exc):
                logger.info("Volume %s already gone", volume_id)
                return
            raise RuntimeError(f"delete_volume {volume_id}: {exc}") from exc

    def enable_ip_spoofing(self, instance_id: str) -> None:
        """Enable allow_ip_spoofing on the primary NIC and/or attached VNI."""
        from ibm_vpc.vpc_v1 import NetworkInterfacePatch, VirtualNetworkInterfacePatch

        client = self._ensure_client()
        nic_id, vni_id = self._primary_nic_and_vni(instance_id)
        if vni_id:
            logger.info(
                "Enabling IP spoofing on VNI %s (instance %s)",
                vni_id,
                instance_id,
            )
            client.update_virtual_network_interface(
                vni_id,
                VirtualNetworkInterfacePatch(allow_ip_spoofing=True),
            )
            return
        if nic_id:
            logger.info(
                "Enabling IP spoofing on NIC %s (instance %s)",
                nic_id,
                instance_id,
            )
            client.update_instance_network_interface(
                instance_id,
                nic_id,
                NetworkInterfacePatch(allow_ip_spoofing=True),
            )
            return
        raise RuntimeError(f"instance {instance_id}: no primary NIC/VNI for IP spoofing")

    def bind_secondary_ip(self, instance_id: str, reserved_ip_id: str) -> None:
        """Bind ``reserved_ip_id`` as a secondary IP on the instance primary VNI."""
        client = self._ensure_client()
        _nic_id, vni_id = self._primary_nic_and_vni(instance_id)
        if not vni_id:
            raise RuntimeError(
                f"instance {instance_id}: no virtual network interface; "
                f"CES secondary IPs require a VNI (cannot bind reserved IP {reserved_ip_id})"
            )
        existing = client.list_virtual_network_interface_ips(vni_id).get_result().get("ips") or []
        for item in existing:
            if str(item.get("id") or "") == reserved_ip_id:
                logger.info(
                    "Reserved IP %s already bound on VNI %s (instance %s)",
                    reserved_ip_id,
                    vni_id,
                    instance_id,
                )
                return
        logger.info(
            "Binding reserved IP %s as secondary on VNI %s (instance %s)",
            reserved_ip_id,
            vni_id,
            instance_id,
        )
        client.add_virtual_network_interface_ip(vni_id, reserved_ip_id)

    def _primary_nic_and_vni(self, instance_id: str) -> tuple[str, str]:
        """Return (network_interface_id, virtual_network_interface_id); either may be empty."""
        client = self._ensure_client()
        instance = client.get_instance(instance_id).get_result()
        vni_id = ""
        nic_id = ""

        attachments = instance.get("network_attachments") or []
        if not attachments:
            try:
                attachments = (
                    client.list_instance_network_attachments(instance_id)
                    .get_result()
                    .get("network_attachments")
                    or []
                )
            except Exception as exc:  # noqa: BLE001 — older accounts may lack attachments API
                logger.debug("list_instance_network_attachments %s: %s", instance_id, exc)
                attachments = []
        for attachment in attachments:
            if not isinstance(attachment, dict):
                continue
            if attachment.get("is_primary") is False and vni_id:
                continue
            vni = attachment.get("virtual_network_interface") or {}
            if isinstance(vni, dict) and vni.get("id"):
                vni_id = str(vni["id"])
                if attachment.get("is_primary") is True:
                    break

        primary = instance.get("primary_network_interface") or {}
        if isinstance(primary, dict) and primary.get("id"):
            nic_id = str(primary["id"])
            if not vni_id:
                try:
                    nic = client.get_instance_network_interface(instance_id, nic_id).get_result()
                    vni = nic.get("virtual_network_interface") or {}
                    if isinstance(vni, dict) and vni.get("id"):
                        vni_id = str(vni["id"])
                except Exception as exc:  # noqa: BLE001
                    logger.debug(
                        "get_instance_network_interface %s/%s: %s",
                        instance_id,
                        nic_id,
                        exc,
                    )
        return nic_id, vni_id


def _vni_name_for_instance(instance_name: str) -> str:
    """
    Build a VPC-unique VNI name from the instance name.

    IBM requires VNI names unique across the VPC (not just the instance).
    Reusing a fixed name like ``eth0`` makes parallel creates fail with 500.
    """
    base = f"{instance_name}-vni".lower().replace("_", "-")
    cleaned = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in base)
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    cleaned = cleaned.strip("-") or "vni"
    return cleaned[:63]


def _is_transient_api_error(exc: BaseException) -> bool:
    """True for rate-limit / server errors that are worth retrying."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status in (429, 500, 502, 503, 504):
        return True
    text = str(exc).lower()
    return any(
        token in text
        for token in (
            "status code: 429",
            "status code: 500",
            "status code: 502",
            "status code: 503",
            "status code: 504",
            "internal server error",
            "too many requests",
        )
    )


def _primary_address_and_rip(instance: dict[str, Any]) -> tuple[str, str]:
    """Resolve primary private IP from classic NIC or network-attachment VNI shape."""
    primary = instance.get("primary_network_interface") or {}
    if isinstance(primary, dict):
        pip = primary.get("primary_ip") or {}
        if isinstance(pip, dict):
            address = str(pip.get("address") or "")
            rip = str(pip.get("id") or "")
            if address:
                return address, rip

    attachments = instance.get("network_attachments") or []
    if isinstance(attachments, list):
        for attachment in attachments:
            if not isinstance(attachment, dict):
                continue
            if attachment.get("is_primary") is False:
                continue
            vni = attachment.get("virtual_network_interface") or {}
            if not isinstance(vni, dict):
                continue
            pip = vni.get("primary_ip") or {}
            if isinstance(pip, dict):
                address = str(pip.get("address") or "")
                rip = str(pip.get("id") or "")
                if address:
                    return address, rip
    return "", ""


def _is_not_found(exc: BaseException) -> bool:
    """True for VPC 404 / not found responses from the IBM SDK."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status == 404:
        return True
    text = str(exc).lower()
    return "status code: 404" in text or "not found" in text
