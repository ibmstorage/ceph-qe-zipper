"""Live OpenShift Virtualization provider implementing CloudProvider."""

from __future__ import annotations

import base64
import ipaddress
import logging
import socket
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from constants.defaults import TAG_ENV, TAG_ROLE
from library.ibmcloud.types import CloudIds, ProvisionedNode
from library.ocpvirt.names import cloudinit_secret_name, sanitize_k8s_name
from library.ocpvirt.vm_cr import (
    CDI_GROUP,
    CDI_VERSION,
    DEFAULT_ROOT_DISK,
    KUBEVIRT_GROUP,
    KUBEVIRT_VERSION,
    build_cloudinit_userdata,
    build_datavolume_spec,
    build_virtualmachine_cr,
    data_disk_devices,
    resolve_image_name,
)

logger = logging.getLogger(__name__)

_VM_READY_TIMEOUT = 3600
_IP_WAIT_TIMEOUT = 600
_SSH_WAIT_TIMEOUT = 600
_UNASSIGNED_IPV4 = str(ipaddress.IPv4Address(0))


class OcpVirtProvider:
    """Provision KubeVirt VirtualMachines; CES secondary bind is a no-op on Multus L2."""

    data_disk_devices = staticmethod(data_disk_devices)

    def __init__(
        self,
        ocp: dict[str, Any],
        *,
        token: str,
        ssh_authorized_keys: list[str] | None = None,
        ssl_ca_cert: str = "",
        certificate_authority_data: str = "",
    ) -> None:
        if not token:
            raise ValueError("ocpvirt token is required in credentials.yaml")
        self._ocp = dict(ocp)
        self._token = token
        self._ssh_keys = list(ssh_authorized_keys or [])
        self._ssl_ca_cert = ssl_ca_cert
        self._ca_data = certificate_authority_data
        self._namespace = str(ocp["namespace"])
        self._reserved_ips: dict[str, str] = {}
        self._ces_seq = 0
        self._ca_temp: str | None = None
        # kubernetes ApiClient is not thread-safe. Parallel provision (create + wait
        # on other VSIs) must not share one client — that corrupts requests and
        # surfaces as bogus 404s (e.g. cloud-init Secret "not found" mid-create).
        self._local = threading.local()
        self._api_lock = threading.RLock()
        self._ip_lock = threading.Lock()
        self._ca_lock = threading.Lock()

    def _clients(self) -> tuple[Any, Any]:
        custom = getattr(self._local, "custom", None)
        core = getattr(self._local, "core", None)
        if custom is not None and core is not None:
            return custom, core
        from kubernetes import client

        configuration = client.Configuration()
        configuration.host = str(self._ocp["server"]).rstrip("/")
        configuration.api_key["authorization"] = self._token
        configuration.api_key_prefix["authorization"] = "Bearer"
        configuration.verify_ssl = True
        if self._ssl_ca_cert:
            configuration.ssl_ca_cert = str(Path(self._ssl_ca_cert).expanduser())
        elif self._ca_data:
            with self._ca_lock:
                if self._ca_temp is None:
                    pem = base64.b64decode(self._ca_data)
                    handle = tempfile.NamedTemporaryFile(
                        prefix="ocpvirt-ca-", suffix=".crt", delete=False
                    )
                    handle.write(pem)
                    handle.flush()
                    handle.close()
                    self._ca_temp = handle.name
            configuration.ssl_ca_cert = self._ca_temp
        api_client = client.ApiClient(configuration)
        custom = client.CustomObjectsApi(api_client)
        core = client.CoreV1Api(api_client)
        self._local.custom = custom
        self._local.core = core
        return custom, core

    def lookup(self) -> CloudIds:
        """Return stub CloudIds; OCP uses namespace/image from the profile."""
        image = resolve_image_name(
            str(self._ocp.get("image_name") or "datasource://rhel96"),
            self._ocp.get("datasources") if isinstance(self._ocp.get("datasources"), dict) else {},
        )
        return CloudIds(
            vpc_id="ocpvirt",
            subnet_id=str(self._ocp.get("network") or "default"),
            security_group_id="ocpvirt",
            ssh_key_ids=("cloud-init",),
            image_id=image,
            zone=self._namespace,
            resource_group_id=str(self._ocp.get("storage_class") or ""),
        )

    def create_reserved_ip(self, name: str) -> tuple[str, str]:
        """Track CES pool IPs; node primaries are placeholders (DHCP after VM create)."""
        with self._ip_lock:
            if "-ces-" in name:
                address = self._next_ces_address()
            else:
                address = _UNASSIGNED_IPV4
            rip_id = f"rip-{sanitize_k8s_name(name)}"
            self._reserved_ips[rip_id] = address
            return rip_id, address

    def find_reserved_ip_by_name(self, name: str) -> tuple[str, str] | None:
        with self._ip_lock:
            rip_id = f"rip-{sanitize_k8s_name(name)}"
            address = self._reserved_ips.get(rip_id)
            if address is None:
                return None
            return rip_id, address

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
        del zone
        custom, core = self._clients()
        vm_name = sanitize_k8s_name(name)
        namespace = self._namespace
        storage_class = str(self._ocp["storage_class"])
        network = str(self._ocp.get("network") or "default")
        root_disk = str(self._ocp.get("root_disk_size") or DEFAULT_ROOT_DISK)
        instancetype = self._instancetype(profile)
        access_modes = self._ocp.get("access_modes") or ["ReadWriteOnce"]
        if isinstance(access_modes, str):
            access_modes = [access_modes]
        image = resolve_image_name(
            image_id,
            self._ocp.get("datasources") if isinstance(self._ocp.get("datasources"), dict) else {},
        )

        # Serialize VM create mutations (DV + secret + VM) across workers.
        with self._api_lock:
            data_vols = self._create_blank_volumes(
                custom,
                vm_name=vm_name,
                count=volume_count,
                capacity_gb=volume_capacity_gb,
                storage_class=storage_class,
                access_modes=list(access_modes),
            )
            secret = cloudinit_secret_name(vm_name)
            self._ensure_cloudinit_secret(core, secret)
            labels = {TAG_ENV: tags.get(TAG_ENV, ""), TAG_ROLE: tags.get(TAG_ROLE, "")}
            body = build_virtualmachine_cr(
                node_name=name,
                namespace=namespace,
                image_name=image,
                storage_class=storage_class,
                network=network,
                root_disk_size=root_disk,
                instancetype_name=instancetype,
                cloudinit_secret=secret,
                data_volume_names=data_vols,
                access_modes=list(access_modes),
                labels={k: v for k, v in labels.items() if v},
                secure_boot=bool(self._ocp.get("secure_boot", False)),
            )
            logger.info("Creating VirtualMachine %s in namespace %s", vm_name, namespace)
            try:
                custom.create_namespaced_custom_object(
                    group=KUBEVIRT_GROUP,
                    version=KUBEVIRT_VERSION,
                    namespace=namespace,
                    plural="virtualmachines",
                    body=body,
                )
            except Exception as exc:
                if getattr(exc, "status", None) != 409:
                    raise
                logger.warning("VirtualMachine %s already exists; waiting for ready", vm_name)

        self._wait_vm_ready(custom, vm_name)
        private_ip = self._wait_ip(custom, vm_name)
        devices = data_disk_devices(volume_count)
        return ProvisionedNode(
            node_id=tags.get("node-id", name),
            name=name,
            instance_id=vm_name,
            private_ip=private_ip,
            reserved_ip_id=reserved_ip_id,
            role=tags.get(TAG_ROLE, "scale"),
            volume_ids=tuple(data_vols),
            devices=devices,
        )

    def find_instance_by_name(self, name: str) -> ProvisionedNode | None:
        custom, _ = self._clients()
        vm_name = sanitize_k8s_name(name)
        try:
            vm = custom.get_namespaced_custom_object(
                group=KUBEVIRT_GROUP,
                version=KUBEVIRT_VERSION,
                namespace=self._namespace,
                plural="virtualmachines",
                name=vm_name,
            )
        except Exception as exc:
            if getattr(exc, "status", None) == 404:
                return None
            raise
        ip = self._vmi_ip(custom, vm_name) or ""
        volume_ids = tuple(self._data_volume_names(vm))
        return ProvisionedNode(
            node_id=name,
            name=name,
            instance_id=vm_name,
            private_ip=ip,
            reserved_ip_id="",
            role="scale",
            volume_ids=volume_ids,
            devices=data_disk_devices(len(volume_ids)),
        )

    def wait_instance_running(self, instance_id: str, *, name: str = "") -> ProvisionedNode:
        custom, _ = self._clients()
        self._wait_vm_ready(custom, instance_id)
        ip = self._wait_ip(custom, instance_id)
        found = self.find_instance_by_name(name or instance_id)
        if found is None:
            raise RuntimeError(f"VirtualMachine {instance_id} missing after wait")
        return ProvisionedNode(
            node_id=found.node_id,
            name=found.name,
            instance_id=found.instance_id,
            private_ip=ip or found.private_ip,
            reserved_ip_id=found.reserved_ip_id,
            role=found.role,
            volume_ids=found.volume_ids,
            devices=found.devices,
        )

    def wait_ssh_ready(self, host: str, timeout: int = _SSH_WAIT_TIMEOUT) -> None:
        if not host or host == _UNASSIGNED_IPV4:
            raise RuntimeError("cannot wait for SSH on empty host")
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with socket.create_connection((host, 22), timeout=5):
                    return
            except OSError:
                time.sleep(5)
        raise TimeoutError(f"SSH not ready on {host} after {timeout}s")

    def list_by_tag(self, env_name: str) -> dict[str, list[str]]:
        """List VMs and blank DataVolumes whose names start with the env prefix."""
        custom, _ = self._clients()
        prefix = sanitize_k8s_name(env_name)
        instances: list[str] = []
        volumes: list[str] = []
        try:
            vms = custom.list_namespaced_custom_object(
                group=KUBEVIRT_GROUP,
                version=KUBEVIRT_VERSION,
                namespace=self._namespace,
                plural="virtualmachines",
            )
        except Exception as exc:
            raise RuntimeError(f"list VirtualMachines failed: {exc}") from exc
        for item in vms.get("items") or []:
            name = str((item.get("metadata") or {}).get("name") or "")
            if name.startswith(prefix):
                instances.append(name)
                volumes.extend(self._data_volume_names(item))
        try:
            dvs = custom.list_namespaced_custom_object(
                group=CDI_GROUP,
                version=CDI_VERSION,
                namespace=self._namespace,
                plural="datavolumes",
            )
        except Exception as exc:
            logger.warning("list DataVolumes failed: %s", exc)
            dvs = {"items": []}
        for item in dvs.get("items") or []:
            name = str((item.get("metadata") or {}).get("name") or "")
            if name.startswith(prefix) and name not in volumes:
                volumes.append(name)
        return {"instances": instances, "reserved_ips": [], "volumes": volumes}

    def delete_instance(self, instance_id: str) -> None:
        custom, core = self._clients()
        try:
            custom.delete_namespaced_custom_object(
                group=KUBEVIRT_GROUP,
                version=KUBEVIRT_VERSION,
                namespace=self._namespace,
                plural="virtualmachines",
                name=instance_id,
                body={},
            )
        except Exception as exc:
            if getattr(exc, "status", None) != 404:
                raise
        self._wait_vm_gone(custom, instance_id)
        secret = cloudinit_secret_name(instance_id)
        try:
            core.delete_namespaced_secret(secret, self._namespace)
        except Exception as exc:
            if getattr(exc, "status", None) != 404:
                logger.warning("delete cloud-init Secret %s failed: %s", secret, exc)

    def wait_instances_deleted(
        self,
        instance_ids: list[str],
        *,
        timeout: int = 900,
    ) -> None:
        custom, _ = self._clients()
        deadline = time.time() + timeout
        pending = set(instance_ids)
        while pending and time.time() < deadline:
            still: set[str] = set()
            for name in pending:
                try:
                    custom.get_namespaced_custom_object(
                        group=KUBEVIRT_GROUP,
                        version=KUBEVIRT_VERSION,
                        namespace=self._namespace,
                        plural="virtualmachines",
                        name=name,
                    )
                    still.add(name)
                except Exception as exc:
                    if getattr(exc, "status", None) != 404:
                        raise
            pending = still
            if pending:
                time.sleep(5)
        if pending:
            raise TimeoutError(f"VirtualMachines still present: {sorted(pending)}")

    def delete_reserved_ip(self, reserved_ip_id: str) -> None:
        self._reserved_ips.pop(reserved_ip_id, None)

    def delete_volume(self, volume_id: str) -> None:
        custom, _ = self._clients()
        try:
            custom.delete_namespaced_custom_object(
                group=CDI_GROUP,
                version=CDI_VERSION,
                namespace=self._namespace,
                plural="datavolumes",
                name=volume_id,
                body={},
            )
        except Exception as exc:
            if getattr(exc, "status", None) != 404:
                raise

    def enable_ip_spoofing(self, instance_id: str) -> None:
        """No-op on Multus L2; Scale configures CES aliases in-guest."""
        logger.debug("ocpvirt: enable_ip_spoofing skipped for %s", instance_id)

    def bind_secondary_ip(self, instance_id: str, reserved_ip_id: str) -> None:
        """No-op on Multus L2; CES IP is tracked for toolkit only."""
        address = self._reserved_ips.get(reserved_ip_id, reserved_ip_id)
        logger.info(
            "ocpvirt: CES address %s for %s (guest/toolkit only; no cloud bind)",
            address,
            instance_id,
        )

    def _instancetype(self, profile: str) -> str:
        """Map node instance_profile to a VirtualMachineClusterInstancetype name."""
        default = str(self._ocp.get("profile") or "o1.large")
        raw = (profile or "").strip()
        # ibm_cloud-style defaults from shared provision helpers are not valid here.
        if not raw or raw.startswith("bx2-"):
            return default
        return raw

    def _next_ces_address(self) -> str:
        pool = self._ocp.get("ces_ip_pool")
        if isinstance(pool, list) and pool:
            if self._ces_seq >= len(pool):
                raise RuntimeError(
                    f"ces_ip_pool exhausted ({len(pool)} addresses); add more to the ocpvirt profile"
                )
            address = str(pool[self._ces_seq])
            self._ces_seq += 1
            return address
        start = str(self._ocp.get("ces_ip_start") or "").strip()
        if not start:
            raise ValueError(
                "ocpvirt profile needs ces_ip_pool (list) or ces_ip_start "
                "(e.g. 192.168.0.210) for CES/VIP addresses"
            )
        base = ipaddress.ip_address(start)
        address = str(base + self._ces_seq)
        self._ces_seq += 1
        return address

    def _create_blank_volumes(
        self,
        custom: Any,
        *,
        vm_name: str,
        count: int,
        capacity_gb: int,
        storage_class: str,
        access_modes: list[str],
    ) -> list[str]:
        if count < 1:
            return []
        size = f"{max(capacity_gb, 1)}Gi"
        names: list[str] = []
        for index in range(count):
            vol_name = f"{vm_name}-vol-{index}"
            body = {
                "apiVersion": f"{CDI_GROUP}/{CDI_VERSION}",
                "kind": "DataVolume",
                "metadata": {
                    "name": vol_name,
                    "namespace": self._namespace,
                    "labels": {"app": "ceph-zypper"},
                },
                "spec": build_datavolume_spec(
                    name=vol_name,
                    storage_class=storage_class,
                    size=size,
                    source=None,
                    access_modes=access_modes,
                )["spec"],
            }
            try:
                custom.create_namespaced_custom_object(
                    group=CDI_GROUP,
                    version=CDI_VERSION,
                    namespace=self._namespace,
                    plural="datavolumes",
                    body=body,
                )
                logger.info("Created blank DataVolume %s (%s)", vol_name, size)
            except Exception as exc:
                if getattr(exc, "status", None) != 409:
                    raise
                logger.warning("DataVolume %s already exists", vol_name)
            names.append(vol_name)
        return names

    def _ensure_cloudinit_secret(self, core: Any, secret_name: str) -> None:
        """Create or replace the cloud-init Secret (safe under parallel provision).

        Caller must already hold ``_api_lock`` (create_vsi does). Retries briefly
        so a transient API glitch cannot leave the VM create without userdata.
        """
        from kubernetes import client
        from kubernetes.client.rest import ApiException

        userdata = build_cloudinit_userdata(ssh_authorized_keys=self._ssh_keys)
        body = client.V1Secret(
            api_version="v1",
            kind="Secret",
            metadata=client.V1ObjectMeta(
                name=secret_name,
                namespace=self._namespace,
                labels={"app": "ceph-zypper", "ceph-zypper/cloudinit": "true"},
            ),
            type="Opaque",
            string_data={"userdata": userdata},
        )
        last: BaseException | None = None
        for attempt in range(1, 4):
            try:
                try:
                    existing = core.read_namespaced_secret(secret_name, self._namespace)
                    meta = getattr(body, "metadata", None)
                    existing_meta = getattr(existing, "metadata", None)
                    if meta is not None and existing_meta is not None:
                        meta.resource_version = existing_meta.resource_version
                    core.replace_namespaced_secret(secret_name, self._namespace, body)
                    logger.info("Replaced cloud-init Secret %s", secret_name)
                    return
                except ApiException as exc:
                    if getattr(exc, "status", None) != 404:
                        raise
                try:
                    core.create_namespaced_secret(self._namespace, body)
                    logger.info("Created cloud-init Secret %s", secret_name)
                    return
                except ApiException as exc:
                    if getattr(exc, "status", None) != 409:
                        raise
                    # Lost a create race: re-read and replace with resourceVersion.
                    existing = core.read_namespaced_secret(secret_name, self._namespace)
                    meta = getattr(body, "metadata", None)
                    existing_meta = getattr(existing, "metadata", None)
                    if meta is not None and existing_meta is not None:
                        meta.resource_version = existing_meta.resource_version
                    core.replace_namespaced_secret(secret_name, self._namespace, body)
                    logger.info("Replaced cloud-init Secret %s after create race", secret_name)
                    return
            except ApiException as exc:
                last = exc
                logger.warning(
                    "cloud-init Secret %s attempt %s/3 failed: %s",
                    secret_name,
                    attempt,
                    exc,
                )
                time.sleep(1.0 * attempt)
        assert last is not None
        raise last

    def _wait_vm_ready(self, custom: Any, vm_name: str) -> None:
        deadline = time.time() + _VM_READY_TIMEOUT
        started = time.time()
        last_log = 0.0
        while time.time() < deadline:
            vm = custom.get_namespaced_custom_object(
                group=KUBEVIRT_GROUP,
                version=KUBEVIRT_VERSION,
                namespace=self._namespace,
                plural="virtualmachines",
                name=vm_name,
            )
            status = vm.get("status") or {}
            printable = str(status.get("printableStatus") or "")
            for condition in status.get("conditions") or []:
                if condition.get("type") == "Ready" and condition.get("status") == "True":
                    return
            if printable in {"Running", "Ready"}:
                return
            elapsed = time.time() - started
            if elapsed - last_log >= 30:
                logger.info(
                    "Still waiting for VirtualMachine %s Ready (status=%s, %.0fs elapsed)",
                    vm_name,
                    printable or "unknown",
                    elapsed,
                )
                last_log = elapsed
            time.sleep(10)
        raise TimeoutError(f"VirtualMachine {vm_name} not ready after {_VM_READY_TIMEOUT}s")

    def _wait_ip(self, custom: Any, vm_name: str) -> str:
        deadline = time.time() + _IP_WAIT_TIMEOUT
        started = time.time()
        last_log = 0.0
        while time.time() < deadline:
            ip = self._vmi_ip(custom, vm_name)
            if ip:
                return ip
            elapsed = time.time() - started
            if elapsed - last_log >= 30:
                logger.info(
                    "Still waiting for guest IP on %s (%.0fs elapsed)",
                    vm_name,
                    elapsed,
                )
                last_log = elapsed
            time.sleep(5)
        raise TimeoutError(f"No guest IP for VirtualMachine {vm_name} after {_IP_WAIT_TIMEOUT}s")

    def _vmi_ip(self, custom: Any, vm_name: str) -> str:
        try:
            vmi = custom.get_namespaced_custom_object(
                group=KUBEVIRT_GROUP,
                version=KUBEVIRT_VERSION,
                namespace=self._namespace,
                plural="virtualmachineinstances",
                name=vm_name,
            )
        except Exception as exc:
            if getattr(exc, "status", None) == 404:
                return ""
            raise
        return self._pick_guest_ipv4((vmi.get("status") or {}).get("interfaces") or [])

    @staticmethod
    def _pick_guest_ipv4(interfaces: list[Any]) -> str:
        """Return first non-link-local IPv4 from VMI status.interfaces."""
        for iface in interfaces:
            if not isinstance(iface, dict):
                continue
            candidates: list[str] = []
            for part in str(iface.get("ipAddress") or "").split(","):
                if part.strip():
                    candidates.append(part.strip())
            for item in iface.get("ipAddresses") or []:
                text = str(item).strip()
                if text:
                    candidates.append(text)
            for candidate in candidates:
                try:
                    parsed = ipaddress.ip_address(candidate.split("/")[0])
                except ValueError:
                    continue
                if parsed.version != 4:
                    continue
                if parsed.is_link_local or parsed.is_loopback or parsed.is_unspecified:
                    continue
                return str(parsed)
        return ""

    def _wait_vm_gone(self, custom: Any, vm_name: str, timeout: int = 600) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                custom.get_namespaced_custom_object(
                    group=KUBEVIRT_GROUP,
                    version=KUBEVIRT_VERSION,
                    namespace=self._namespace,
                    plural="virtualmachines",
                    name=vm_name,
                )
            except Exception as exc:
                if getattr(exc, "status", None) == 404:
                    return
                raise
            time.sleep(5)
        raise TimeoutError(f"VirtualMachine {vm_name} still present after delete")

    @staticmethod
    def _data_volume_names(vm: dict[str, Any]) -> list[str]:
        names: list[str] = []
        for template in vm.get("spec", {}).get("dataVolumeTemplates") or []:
            name = (template.get("metadata") or {}).get("name")
            if name:
                names.append(str(name))
        for vol in vm.get("spec", {}).get("template", {}).get("spec", {}).get("volumes") or []:
            dv = vol.get("dataVolume") or {}
            name = dv.get("name")
            if name and str(name) not in names and not str(name).endswith("-root"):
                names.append(str(name))
        return names
