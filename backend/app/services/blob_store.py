"""Blob storage abstraction supporting local disk staging and Cloudflare R2."""

from abc import ABC, abstractmethod
import os
from pathlib import Path, PurePosixPath
import shutil
from typing import Any
import uuid

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.core.exceptions import BadRequestError


class DatasetBlobStore(ABC):
    """Unified interface for persisting cleaned dataset artifacts across local & R2."""

    @abstractmethod
    def put_bytes(self, blob_key: str, data: bytes, *, content_type: str = "application/octet-stream") -> int:
        """Persist raw bytes under blob_key and return stored byte count."""

    @abstractmethod
    def get_bytes(self, blob_key: str) -> bytes:
        """Read stored bytes for blob_key, raising FileNotFoundError if absent."""

    def open_binary_stream(self, blob_key: str) -> Any:
        """Return readable binary stream for blob_key (override for zero-copy streaming)."""
        from io import BytesIO

        return BytesIO(self.get_bytes(blob_key))

    @abstractmethod
    def exists(self, blob_key: str) -> bool:
        """Return True if blob_key currently exists in the backing store."""

    @abstractmethod
    def delete_prefix(self, prefix: str) -> None:
        """Delete all objects stored beneath a dataset prefix cleanly."""

    @abstractmethod
    def health_check(self) -> bool:
        """Verify storage backend availability without mutating user datasets."""


def _validate_relative_posix_key(raw_key: str) -> PurePosixPath:
    """Normalize and reject traversal or absolute blob keys."""
    cleaned = raw_key.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ":" in cleaned:
        raise BadRequestError(code="INVALID_BLOB_KEY", message="Invalid dataset storage key.")
    posix = PurePosixPath(cleaned)
    if any(part in ("..", "") for part in posix.parts):
        raise BadRequestError(code="INVALID_BLOB_KEY", message="Invalid dataset storage key.")
    return posix


class LocalDiskBlobStore(DatasetBlobStore):
    """Local filesystem DatasetBlobStore rooted in backend/tmp/ (or configured dir)."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()

    def _resolve_safe(self, blob_key: str) -> Path:
        posix = _validate_relative_posix_key(blob_key)
        candidate = (self.root_dir / Path(*posix.parts)).resolve()
        if not candidate.is_relative_to(self.root_dir) or candidate == self.root_dir:
            raise BadRequestError(
                code="INVALID_BLOB_KEY",
                message="Storage key escapes configured storage root.",
            )
        return candidate

    def put_bytes(
        self,
        blob_key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> int:
        del content_type
        target = self._resolve_safe(blob_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_bytes(data)
            os.replace(tmp_path, target)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        return len(data)

    def get_bytes(self, blob_key: str) -> bytes:
        target = self._resolve_safe(blob_key)
        if not target.is_file():
            raise FileNotFoundError(blob_key)
        return target.read_bytes()

    def open_binary_stream(self, blob_key: str) -> Any:
        target = self._resolve_safe(blob_key)
        if not target.is_file():
            raise FileNotFoundError(blob_key)
        return target.open("rb")

    def exists(self, blob_key: str) -> bool:
        target = self._resolve_safe(blob_key)
        return target.is_file()

    def delete_prefix(self, prefix: str) -> None:
        target = self._resolve_safe(prefix)
        if target.is_dir():
            shutil.rmtree(target)
        elif target.is_file():
            target.unlink(missing_ok=True)

    def health_check(self) -> bool:
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
            return self.root_dir.is_dir() and os.access(self.root_dir, os.W_OK)
        except OSError:
            return False


class R2BlobStore(DatasetBlobStore):
    """Cloudflare R2 S3-compatible DatasetBlobStore implementation via boto3."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        client: Any | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self._client = client or boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
        )

    def put_bytes(
        self,
        blob_key: str,
        data: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> int:
        key = _validate_relative_posix_key(blob_key).as_posix()
        self._client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return len(data)

    def get_bytes(self, blob_key: str) -> bytes:
        key = _validate_relative_posix_key(blob_key).as_posix()
        try:
            resp = self._client.get_object(Bucket=self.bucket_name, Key=key)
            return resp["Body"].read()
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError(key) from exc
            raise

    def open_binary_stream(self, blob_key: str) -> Any:
        key = _validate_relative_posix_key(blob_key).as_posix()
        try:
            resp = self._client.get_object(Bucket=self.bucket_name, Key=key)
            return resp["Body"]
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError(key) from exc
            raise

    def exists(self, blob_key: str) -> bool:
        key = _validate_relative_posix_key(blob_key).as_posix()
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"NoSuchKey", "404", "NotFound"}:
                return False
            raise

    def delete_prefix(self, prefix: str) -> None:
        norm_prefix = _validate_relative_posix_key(prefix).as_posix()
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket_name, Prefix=norm_prefix):
            objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if objects:
                self._client.delete_objects(
                    Bucket=self.bucket_name,
                    Delete={"Objects": objects, "Quiet": True},
                )

    def health_check(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
            return True
        except (BotoCoreError, ClientError):
            return False


def get_blob_store(cfg: Settings) -> DatasetBlobStore:
    """Instantiate configured DatasetBlobStore adapter from environment settings."""
    if cfg.storage_backend == "r2":
        return R2BlobStore(
            endpoint_url=cfg.r2_endpoint_url,
            bucket_name=cfg.r2_bucket_name,
            access_key_id=cfg.r2_access_key_id,
            secret_access_key=cfg.r2_secret_access_key,
        )
    return LocalDiskBlobStore(cfg.local_storage_dir)
