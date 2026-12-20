"""S3-compatible object storage. Clients never choose bucket names or object keys."""

from __future__ import annotations

from typing import Any

from skillforge.config import get_settings
from skillforge.errors import Unavailable

CONFIDENTIAL_KINDS = frozenset({"test", "policy", "solution"})
PUBLIC_KINDS = frozenset({"starter", "resource", "setup"})
ALLOWED_MEDIA_TYPES = frozenset(
    {
        "text/plain",
        "text/markdown",
        "application/json",
        "application/pdf",
        "application/zip",
        "image/png",
        "image/jpeg",
    }
)
MAX_ASSET_BYTES = 20 * 1024 * 1024

_client: Any = None


def reset_client() -> None:
    global _client
    _client = None


def visibility_for(kind: str) -> str:
    if kind in CONFIDENTIAL_KINDS:
        return "confidential"
    if kind in PUBLIC_KINDS:
        return "public"
    raise ValueError("unknown asset kind")


def bucket_for(kind: str) -> str:
    settings = get_settings()
    if visibility_for(kind) == "confidential":
        return settings.s3_confidential_bucket
    return settings.s3_assets_bucket


def object_key(*, organization_id: str, version_id: str, visibility: str, asset_id: str) -> str:
    return f"org/{organization_id}/challenges/{version_id}/{visibility}/{asset_id}"


def _s3() -> Any:
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.s3_endpoint or not settings.s3_access_key or not settings.s3_secret_key:
            raise Unavailable("object storage is not configured")
        import boto3

        _client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name="us-east-1",
        )
        for bucket in (settings.s3_assets_bucket, settings.s3_confidential_bucket):
            try:
                _client.head_bucket(Bucket=bucket)
            except Exception:
                _client.create_bucket(Bucket=bucket)
    return _client


def put_object(*, bucket: str, key: str, body: bytes, media_type: str) -> None:
    try:
        _s3().put_object(Bucket=bucket, Key=key, Body=body, ContentType=media_type)
    except Unavailable:
        raise
    except Exception as error:
        raise Unavailable("object storage rejected the upload") from error


def get_object(*, bucket: str, key: str) -> bytes:
    try:
        response = _s3().get_object(Bucket=bucket, Key=key)
        return response["Body"].read()
    except Unavailable:
        raise
    except Exception as error:
        raise Unavailable("object storage rejected the download") from error


def list_keys(*, bucket: str, prefix: str) -> list[str]:
    response = _s3().list_objects_v2(Bucket=bucket, Prefix=prefix)
    return [item["Key"] for item in response.get("Contents", [])]
