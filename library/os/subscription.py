"""Register RHEL guests with subscription-manager before dnf/yum installs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RhsmSpec:
    """Red Hat Subscription Manager settings for BYOL images with empty yum repos."""

    enabled: bool
    org_id: str = ""
    activation_key: str = ""
    username: str = ""
    password: str = ""
    repos: tuple[str, ...] = ()
    auto_attach: bool = True
    serverurl: str = ""
    baseurl: str = ""

    def validate(self) -> None:
        if not self.enabled:
            return
        has_key = bool(self.org_id and self.activation_key)
        has_user = bool(self.username and self.password)
        if not has_key and not has_user:
            raise ValueError(
                "rhel_subscription requires org_id+activation_key "
                "or username+password in credentials.yaml"
            )
        if not self.repos:
            raise ValueError(
                "os profile subscription.repos must list at least one RHSM repository id"
            )


def register_argv(spec: RhsmSpec) -> list[str]:
    """Build subscription-manager register argv. Prefer activation key."""
    spec.validate()
    if spec.org_id and spec.activation_key:
        argv = [
            "subscription-manager",
            "register",
            "--org",
            spec.org_id,
            "--activationkey",
            spec.activation_key,
            "--force",
        ]
    else:
        argv = [
            "subscription-manager",
            "register",
            "--username",
            spec.username,
            "--password",
            spec.password,
            "--force",
        ]
        if spec.auto_attach:
            argv.append("--auto-attach")
    if spec.serverurl:
        argv.extend(["--serverurl", spec.serverurl])
    if spec.baseurl:
        argv.extend(["--baseurl", spec.baseurl])
    return argv


def attach_argv() -> list[str]:
    return ["subscription-manager", "attach", "--auto"]


def enable_repos_argv(repos: tuple[str, ...]) -> list[str]:
    argv = ["subscription-manager", "repos"]
    for repo in repos:
        argv.extend(["--enable", repo])
    return argv


def default_repos_for_major(major: int) -> tuple[str, ...]:
    """CDN repo ids for BaseOS + AppStream + CodeReady for a RHEL major."""
    if major < 8:
        raise ValueError(f"unsupported RHEL major for RHSM defaults: {major}")
    return (
        f"rhel-{major}-for-x86_64-baseos-rpms",
        f"rhel-{major}-for-x86_64-appstream-rpms",
        f"codeready-builder-for-rhel-{major}-x86_64-rpms",
    )


DEFAULT_RHEL9_REPOS: tuple[str, ...] = default_repos_for_major(9)
