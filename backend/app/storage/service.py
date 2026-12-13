import hashlib
import os
import secrets
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Tuple

from app.core.config import get_settings
from app.core.security import get_document_fernet


class StorageBackend(ABC):
    @abstractmethod
    def save_bytes(self, shop_id: str, category: str, extension: str, data: bytes) -> Tuple[str, str, str]:
        """Store encrypted bytes and return (storage_key, stored_filename, sha256_hex)."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Retrieve and decrypt bytes."""

    @abstractmethod
    def delete(self, storage_key: str) -> bool:
        """Securely delete an object. Returns True if removed."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check whether an object exists."""


class LocalEncryptedStorage(StorageBackend):
    """Stores tenant-isolated, Fernet-encrypted blobs strictly outside any static/public directory."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        clean_rel = Path(storage_key)
        if clean_rel.is_absolute() or ".." in clean_rel.parts:
            raise ValueError("Invalid storage key.")
        full = (self.base_dir / clean_rel).resolve()
        if self.base_dir not in full.parents and full != self.base_dir:
            raise ValueError("Storage path traversal blocked.")
        return full

    def save_bytes(self, shop_id: str, category: str, extension: str, data: bytes) -> Tuple[str, str, str]:
        sha256_hex = hashlib.sha256(data).hexdigest()
        safe_ext = "".join(c for c in extension.lower() if c.isalnum())[:12] or "bin"
        stored_filename = f"{secrets.token_hex(16)}.{safe_ext}.enc"
        storage_key = f"{shop_id}/{category}/{stored_filename}"
        dest = self._resolve_safe_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        encrypted = get_document_fernet().encrypt(data)
        tmp_dest = dest.with_suffix(".tmp")
        with open(tmp_dest, "wb") as f:
            f.write(encrypted)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_dest, dest)
        return storage_key, stored_filename, sha256_hex

    def read_bytes(self, storage_key: str) -> bytes:
        src = self._resolve_safe_path(storage_key)
        if not src.exists():
            raise FileNotFoundError(f"Stored object not found: {storage_key}")
        encrypted = src.read_bytes()
        return get_document_fernet().decrypt(encrypted)

    def delete(self, storage_key: str) -> bool:
        try:
            target = self._resolve_safe_path(storage_key)
        except ValueError:
            return False
        if not target.exists():
            return False
        try:
            # Overwrite with zeros before unlinking for basic secure erasure
            size = target.stat().st_size
            with open(target, "r+b") as f:
                f.write(b"\x00" * min(size, 1024 * 1024))
                f.flush()
        except OSError:
            pass
        try:
            target.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    def exists(self, storage_key: str) -> bool:
        try:
            return self._resolve_safe_path(storage_key).exists()
        except ValueError:
            return False


class S3StorageBackend(StorageBackend):
    """S3-compatible encrypted storage adapter (boto3 loaded lazily when STORAGE_BACKEND=s3)."""

    def __init__(self) -> None:
        settings = get_settings()
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Install boto3 to use STORAGE_BACKEND=s3.") from exc

        self.bucket = settings.s3_bucket
        if not self.bucket:
            raise RuntimeError("S3_BUCKET must be configured when STORAGE_BACKEND=s3.")
        self.client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.s3_access_key_id or None,
            aws_secret_access_key=settings.s3_secret_access_key or None,
        )

    def save_bytes(self, shop_id: str, category: str, extension: str, data: bytes) -> Tuple[str, str, str]:
        sha256_hex = hashlib.sha256(data).hexdigest()
        safe_ext = "".join(c for c in extension.lower() if c.isalnum())[:12] or "bin"
        stored_filename = f"{secrets.token_hex(16)}.{safe_ext}.enc"
        storage_key = f"{shop_id}/{category}/{stored_filename}"
        encrypted = get_document_fernet().encrypt(data)
        self.client.put_object(
            Bucket=self.bucket,
            Key=storage_key,
            Body=encrypted,
            ServerSideEncryption="AES256",
        )
        return storage_key, stored_filename, sha256_hex

    def read_bytes(self, storage_key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=storage_key)
        return get_document_fernet().decrypt(resp["Body"].read())

    def delete(self, storage_key: str) -> bool:
        self.client.delete_object(Bucket=self.bucket, Key=storage_key)
        return True

    def exists(self, storage_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=storage_key)
            return True
        except Exception:
            return False


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend.lower() == "s3":
        return S3StorageBackend()
    return LocalEncryptedStorage(settings.storage_path)
