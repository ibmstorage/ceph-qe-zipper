"""boto3 helpers against a CES S3 endpoint. Controllers talk HTTP to CES IPs."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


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
    # Default boto3 CRC32 request checksums confuse older NooBaa/CES S3 builds.
    config_kwargs: dict[str, Any] = {"s3": {"addressing_style": cfg.addressing_style}}
    try:
        config = Config(
            **config_kwargs,
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        )
    except TypeError:
        # botocore older than checksum kwargs
        config = Config(**config_kwargs)
    return boto3.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key,
        aws_secret_access_key=cfg.secret_key,
        region_name=cfg.region_name,
        verify=cfg.verify_ssl,
        config=config,
    )


def list_buckets(client: Any) -> list[str]:
    logger.info("S3 ListBuckets")
    resp = client.list_buckets()
    names = [str(item["Name"]) for item in resp.get("Buckets") or []]
    logger.info("S3 ListBuckets -> %s bucket(s)", len(names))
    return names


def put_object_bytes(client: Any, bucket: str, key: str, body: bytes, **extra: Any) -> None:
    logger.info("S3 PutObject s3://%s/%s (%s bytes)", bucket, key, len(body))
    client.put_object(Bucket=bucket, Key=key, Body=body, **extra)


def get_object_bytes(
    client: Any,
    bucket: str,
    key: str,
    *,
    byte_range: str | None = None,
    version_id: str | None = None,
) -> bytes:
    """GET object body. Optional Range and/or VersionId."""
    kwargs: dict[str, Any] = {"Bucket": bucket, "Key": key}
    if byte_range:
        kwargs["Range"] = byte_range
    if version_id:
        kwargs["VersionId"] = version_id
    logger.info(
        "S3 GetObject s3://%s/%s%s%s",
        bucket,
        key,
        f" Range={byte_range}" if byte_range else "",
        f" VersionId={version_id}" if version_id else "",
    )
    resp = client.get_object(**kwargs)
    data = bytes(resp["Body"].read())
    logger.info("S3 GetObject s3://%s/%s -> %s bytes", bucket, key, len(data))
    return data


def head_object(
    client: Any,
    bucket: str,
    key: str,
    *,
    version_id: str | None = None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"Bucket": bucket, "Key": key}
    if version_id:
        kwargs["VersionId"] = version_id
    logger.info(
        "S3 HeadObject s3://%s/%s%s",
        bucket,
        key,
        f" VersionId={version_id}" if version_id else "",
    )
    return dict(client.head_object(**kwargs))


def list_objects(
    client: Any,
    bucket: str,
    *,
    prefix: str = "",
    max_keys: int | None = None,
) -> list[str]:
    logger.info(
        "S3 ListObjects s3://%s prefix=%r max_keys=%s",
        bucket,
        prefix,
        max_keys,
    )
    kwargs: dict[str, Any] = {"Bucket": bucket}
    if prefix:
        kwargs["Prefix"] = prefix
    if max_keys is not None:
        kwargs["MaxKeys"] = max_keys
    resp = client.list_objects_v2(**kwargs)
    keys = [str(item["Key"]) for item in resp.get("Contents") or []]
    logger.info("S3 ListObjects s3://%s -> %s key(s)", bucket, len(keys))
    return keys


def put_object_tagging(client: Any, bucket: str, key: str, tags: dict[str, str]) -> None:
    tag_set = [{"Key": str(name), "Value": str(value)} for name, value in tags.items()]
    logger.info("S3 PutObjectTagging s3://%s/%s (%s tags)", bucket, key, len(tag_set))
    client.put_object_tagging(Bucket=bucket, Key=key, Tagging={"TagSet": tag_set})


def get_object_tagging(client: Any, bucket: str, key: str) -> dict[str, str]:
    logger.info("S3 GetObjectTagging s3://%s/%s", bucket, key)
    resp = client.get_object_tagging(Bucket=bucket, Key=key)
    return {
        str(item["Key"]): str(item["Value"]) for item in (resp.get("TagSet") or []) if "Key" in item
    }


def delete_object_tagging(client: Any, bucket: str, key: str) -> None:
    logger.info("S3 DeleteObjectTagging s3://%s/%s", bucket, key)
    client.delete_object_tagging(Bucket=bucket, Key=key)


def list_objects_delimited(
    client: Any,
    bucket: str,
    *,
    prefix: str = "",
    delimiter: str = "/",
) -> tuple[list[str], list[str]]:
    """ListObjectsV2 with delimiter; returns (keys, common_prefixes)."""
    logger.info(
        "S3 ListObjects s3://%s prefix=%r delimiter=%r",
        bucket,
        prefix,
        delimiter,
    )
    kwargs: dict[str, Any] = {"Bucket": bucket, "Delimiter": delimiter}
    if prefix:
        kwargs["Prefix"] = prefix
    resp = client.list_objects_v2(**kwargs)
    keys = [str(item["Key"]) for item in resp.get("Contents") or []]
    prefixes = [str(item["Prefix"]) for item in resp.get("CommonPrefixes") or []]
    logger.info(
        "S3 ListObjects s3://%s -> %s key(s), %s prefix(es)",
        bucket,
        len(keys),
        len(prefixes),
    )
    return keys, prefixes


def delete_object(
    client: Any,
    bucket: str,
    key: str,
    *,
    version_id: str | None = None,
    if_match: str | None = None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"Bucket": bucket, "Key": key}
    if version_id:
        kwargs["VersionId"] = version_id
    if if_match:
        kwargs["IfMatch"] = if_match
    logger.info(
        "S3 DeleteObject s3://%s/%s%s%s",
        bucket,
        key,
        f" VersionId={version_id}" if version_id else "",
        f" IfMatch={if_match}" if if_match else "",
    )
    return dict(client.delete_object(**kwargs) or {})


def copy_object(
    client: Any,
    bucket: str,
    source_key: str,
    dest_key: str,
    *,
    source_version_id: str | None = None,
) -> None:
    source: dict[str, str] = {"Bucket": bucket, "Key": source_key}
    if source_version_id:
        source["VersionId"] = source_version_id
    logger.info(
        "S3 CopyObject s3://%s/%s%s -> s3://%s/%s",
        bucket,
        source_key,
        f"@{source_version_id}" if source_version_id else "",
        bucket,
        dest_key,
    )
    client.copy_object(Bucket=bucket, CopySource=source, Key=dest_key)


def delete_objects(client: Any, bucket: str, keys: list[str]) -> None:
    if not keys:
        return
    logger.info("S3 DeleteObjects s3://%s (%s keys)", bucket, len(keys))
    client.delete_objects(
        Bucket=bucket,
        Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
    )


def create_bucket(client: Any, bucket: str) -> None:
    logger.info("S3 CreateBucket s3://%s", bucket)
    client.create_bucket(Bucket=bucket)


def head_bucket(client: Any, bucket: str) -> None:
    logger.info("S3 HeadBucket s3://%s", bucket)
    client.head_bucket(Bucket=bucket)


def delete_bucket(client: Any, bucket: str) -> None:
    logger.info("S3 DeleteBucket s3://%s", bucket)
    client.delete_bucket(Bucket=bucket)


# --- Multipart ---


def create_multipart_upload(client: Any, bucket: str, key: str, **extra: Any) -> str:
    logger.info("S3 CreateMultipartUpload s3://%s/%s", bucket, key)
    resp = client.create_multipart_upload(Bucket=bucket, Key=key, **extra)
    upload_id = str(resp["UploadId"])
    logger.info("S3 CreateMultipartUpload s3://%s/%s -> upload_id=%s", bucket, key, upload_id)
    return upload_id


def upload_part(
    client: Any,
    bucket: str,
    key: str,
    *,
    upload_id: str,
    part_number: int,
    body: bytes,
) -> str:
    logger.info(
        "S3 UploadPart s3://%s/%s part=%s (%s bytes)",
        bucket,
        key,
        part_number,
        len(body),
    )
    resp = client.upload_part(
        Bucket=bucket,
        Key=key,
        UploadId=upload_id,
        PartNumber=part_number,
        Body=body,
    )
    return str(resp["ETag"])


def list_parts(
    client: Any,
    bucket: str,
    key: str,
    *,
    upload_id: str,
) -> list[dict[str, Any]]:
    logger.info("S3 ListParts s3://%s/%s upload_id=%s", bucket, key, upload_id)
    resp = client.list_parts(Bucket=bucket, Key=key, UploadId=upload_id)
    return [dict(item) for item in resp.get("Parts") or []]


def complete_multipart_upload(
    client: Any,
    bucket: str,
    key: str,
    *,
    upload_id: str,
    parts: list[dict[str, Any]],
) -> None:
    logger.info(
        "S3 CompleteMultipartUpload s3://%s/%s (%s parts)",
        bucket,
        key,
        len(parts),
    )
    client.complete_multipart_upload(
        Bucket=bucket,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={"Parts": parts},
    )


def abort_multipart_upload(
    client: Any,
    bucket: str,
    key: str,
    *,
    upload_id: str,
) -> None:
    logger.info("S3 AbortMultipartUpload s3://%s/%s upload_id=%s", bucket, key, upload_id)
    client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)


def list_multipart_uploads(client: Any, bucket: str, *, prefix: str = "") -> list[dict[str, Any]]:
    logger.info("S3 ListMultipartUploads s3://%s prefix=%r", bucket, prefix)
    kwargs: dict[str, Any] = {"Bucket": bucket}
    if prefix:
        kwargs["Prefix"] = prefix
    resp = client.list_multipart_uploads(**kwargs)
    return [dict(item) for item in resp.get("Uploads") or []]


def upload_part_copy(
    client: Any,
    bucket: str,
    key: str,
    *,
    upload_id: str,
    part_number: int,
    copy_source: dict[str, str],
) -> str:
    logger.info(
        "S3 UploadPartCopy s3://%s/%s part=%s from %s",
        bucket,
        key,
        part_number,
        copy_source,
    )
    resp = client.upload_part_copy(
        Bucket=bucket,
        Key=key,
        UploadId=upload_id,
        PartNumber=part_number,
        CopySource=copy_source,
    )
    return str(resp["CopyPartResult"]["ETag"])


# --- Bucket policy / versioning / lifecycle ---


def put_bucket_policy(client: Any, bucket: str, policy: str) -> None:
    logger.info("S3 PutBucketPolicy s3://%s", bucket)
    client.put_bucket_policy(Bucket=bucket, Policy=policy)


def get_bucket_policy(client: Any, bucket: str) -> str:
    logger.info("S3 GetBucketPolicy s3://%s", bucket)
    resp = client.get_bucket_policy(Bucket=bucket)
    return str(resp["Policy"])


def delete_bucket_policy(client: Any, bucket: str) -> None:
    logger.info("S3 DeleteBucketPolicy s3://%s", bucket)
    client.delete_bucket_policy(Bucket=bucket)


def put_bucket_versioning(client: Any, bucket: str, status: str) -> None:
    logger.info("S3 PutBucketVersioning s3://%s status=%s", bucket, status)
    client.put_bucket_versioning(
        Bucket=bucket,
        VersioningConfiguration={"Status": status},
    )


def get_bucket_versioning(client: Any, bucket: str) -> dict[str, Any]:
    logger.info("S3 GetBucketVersioning s3://%s", bucket)
    return dict(client.get_bucket_versioning(Bucket=bucket))


def list_object_versions(client: Any, bucket: str, *, prefix: str = "") -> dict[str, Any]:
    logger.info("S3 ListObjectVersions s3://%s prefix=%r", bucket, prefix)
    kwargs: dict[str, Any] = {"Bucket": bucket}
    if prefix:
        kwargs["Prefix"] = prefix
    return dict(client.list_object_versions(**kwargs))


def put_bucket_lifecycle(client: Any, bucket: str, rules: list[dict[str, Any]]) -> None:
    logger.info("S3 PutBucketLifecycle s3://%s (%s rules)", bucket, len(rules))
    client.put_bucket_lifecycle_configuration(
        Bucket=bucket,
        LifecycleConfiguration={"Rules": rules},
    )


def get_bucket_lifecycle(client: Any, bucket: str) -> list[dict[str, Any]]:
    logger.info("S3 GetBucketLifecycle s3://%s", bucket)
    resp = client.get_bucket_lifecycle_configuration(Bucket=bucket)
    return [dict(item) for item in resp.get("Rules") or []]


def delete_bucket_lifecycle(client: Any, bucket: str) -> None:
    logger.info("S3 DeleteBucketLifecycle s3://%s", bucket)
    client.delete_bucket_lifecycle(Bucket=bucket)


# --- CORS / ACL / Object Lock (optional APIs; tests skip if unsupported) ---


def put_bucket_cors(client: Any, bucket: str, rules: list[dict[str, Any]]) -> None:
    logger.info("S3 PutBucketCors s3://%s (%s rules)", bucket, len(rules))
    client.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": rules})


def get_bucket_cors(client: Any, bucket: str) -> list[dict[str, Any]]:
    logger.info("S3 GetBucketCors s3://%s", bucket)
    resp = client.get_bucket_cors(Bucket=bucket)
    return [dict(item) for item in resp.get("CORSRules") or []]


def delete_bucket_cors(client: Any, bucket: str) -> None:
    logger.info("S3 DeleteBucketCors s3://%s", bucket)
    client.delete_bucket_cors(Bucket=bucket)


def get_bucket_acl(client: Any, bucket: str) -> dict[str, Any]:
    logger.info("S3 GetBucketAcl s3://%s", bucket)
    return dict(client.get_bucket_acl(Bucket=bucket))


def get_object_acl(client: Any, bucket: str, key: str) -> dict[str, Any]:
    logger.info("S3 GetObjectAcl s3://%s/%s", bucket, key)
    return dict(client.get_object_acl(Bucket=bucket, Key=key))


def get_object_lock_configuration(client: Any, bucket: str) -> dict[str, Any]:
    logger.info("S3 GetObjectLockConfiguration s3://%s", bucket)
    return dict(client.get_object_lock_configuration(Bucket=bucket))
