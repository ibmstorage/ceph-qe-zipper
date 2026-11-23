"""boto3 helpers against a CES S3 endpoint. Controllers talk HTTP to CES IPs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class S3ClientConfig:
    endpoint_url: str
    access_key: str
    secret_key: str
    region_name: str = "us-east-1"
    addressing_style: str = "path"
    # Lab CES often uses self-signed TLS when ALLOW_HTTP=false.
    verify_ssl: bool = True


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_s3_client(cfg: S3ClientConfig) -> Any:
    """Return a boto3 S3 client (path-style for CES)."""
    try:
        import boto3
        from botocore.client import Config
    except ImportError as exc:  # pragma: no cover - optional until installed
        raise RuntimeError("boto3 is required for CES S3 API tests; pip install boto3") from exc
    return boto3.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key,
        aws_secret_access_key=cfg.secret_key,
        region_name=cfg.region_name,
        verify=cfg.verify_ssl,
        config=Config(s3={"addressing_style": cfg.addressing_style}),
    )


def list_buckets(client: Any) -> list[str]:
    resp = client.list_buckets()
    return [str(item["Name"]) for item in resp.get("Buckets") or []]


def put_object_bytes(client: Any, bucket: str, key: str, body: bytes, **extra: Any) -> None:
    client.put_object(Bucket=bucket, Key=key, Body=body, **extra)


def get_object_bytes(client: Any, bucket: str, key: str) -> bytes:
    resp = client.get_object(Bucket=bucket, Key=key)
    return bytes(resp["Body"].read())


def head_object(client: Any, bucket: str, key: str) -> dict[str, Any]:
    return dict(client.head_object(Bucket=bucket, Key=key))


def list_objects(client: Any, bucket: str, *, prefix: str = "") -> list[str]:
    kwargs: dict[str, Any] = {"Bucket": bucket}
    if prefix:
        kwargs["Prefix"] = prefix
    resp = client.list_objects_v2(**kwargs)
    return [str(item["Key"]) for item in resp.get("Contents") or []]


def delete_object(client: Any, bucket: str, key: str) -> None:
    client.delete_object(Bucket=bucket, Key=key)


def copy_object(client: Any, bucket: str, source_key: str, dest_key: str) -> None:
    client.copy_object(
        Bucket=bucket,
        CopySource={"Bucket": bucket, "Key": source_key},
        Key=dest_key,
    )


def delete_objects(client: Any, bucket: str, keys: list[str]) -> None:
    if not keys:
        return
    client.delete_objects(
        Bucket=bucket,
        Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
    )


def create_bucket(client: Any, bucket: str) -> None:
    client.create_bucket(Bucket=bucket)


def head_bucket(client: Any, bucket: str) -> None:
    client.head_bucket(Bucket=bucket)


def delete_bucket(client: Any, bucket: str) -> None:
    client.delete_bucket(Bucket=bucket)
