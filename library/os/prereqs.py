"""Package names from the Storage Scale install prerequisites. No --skip-broken."""

from __future__ import annotations

BASE_PREREQS: tuple[str, ...] = (
    "cpp",
    "gcc",
    "gcc-c++",
    "binutils",
    "numactl",
    "make",
    "elfutils",
    "elfutils-devel",
    "rpcbind",
    "sssd-tools",
    "openldap-clients",
    "bind-utils",
    "net-tools",
    "krb5-workstation",
    "python3.12",
    # Required by spectrumscale install --precheck on RHEL 9 (admin / protocol nodes).
    "nftables",
    # Required by spectrumscale deploy --precheck when CES S3 (NooBaa) is enabled.
    "bzip2",
)


def prereq_packages(kernel_release: str) -> tuple[str, ...]:
    """Return the install set for the running kernel. An empty release is an error."""
    if not kernel_release or kernel_release.startswith("-"):
        raise ValueError("kernel release is required")
    return (
        f"kernel-devel-{kernel_release}",
        f"kernel-headers-{kernel_release}",
        *BASE_PREREQS,
    )
