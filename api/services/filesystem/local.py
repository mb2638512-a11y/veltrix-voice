import hashlib
import hmac
import os
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import quote

import aiofiles

from .base import AsyncReadable, BaseFileSystem


class LocalFileSystem(BaseFileSystem):
    """Local filesystem implementation with HMAC-signed HTTP URLs for VELTRIX standalone/local mode."""

    def __init__(self, base_path: str, secret_key: str = "veltrix-local-storage-secret"):
        self.base_path = str(Path(base_path).resolve())
        self.secret_key = secret_key.encode("utf-8")
        os.makedirs(self.base_path, exist_ok=True)

    def resolve_safe_path(self, file_path: str) -> Path:
        """Resolve a storage path inside base_path and reject path traversal."""
        cleaned = file_path.lstrip("/\\")
        target = (Path(self.base_path) / cleaned).resolve()
        base = Path(self.base_path).resolve()
        if target != base and base not in target.parents:
            raise ValueError("Invalid storage path traversal attempt")
        return target

    def sign_path(self, method: str, file_path: str, expires_at: int) -> str:
        payload = f"{method.upper()}:{file_path.lstrip('/')}:{expires_at}".encode("utf-8")
        return hmac.new(self.secret_key, payload, hashlib.sha256).hexdigest()

    def verify_signature(self, method: str, file_path: str, expires_at: int, signature: str) -> bool:
        if expires_at < int(time.time()):
            return False
        expected = self.sign_path(method, file_path, expires_at)
        return hmac.compare_digest(expected, signature)

    async def acreate_file(self, file_path: str, content: AsyncReadable) -> bool:
        try:
            full_path = self.resolve_safe_path(file_path)
            full_path.parent.mkdir(parents=True, exist_ok=True)
            async with aiofiles.open(full_path, "wb") as f:
                await f.write(await content.read())
            return True
        except Exception:
            return False

    async def aupload_file(self, local_path: str, destination_path: str) -> bool:
        try:
            full_dest_path = self.resolve_safe_path(destination_path)
            full_dest_path.parent.mkdir(parents=True, exist_ok=True)
            async with (
                aiofiles.open(local_path, "rb") as src,
                aiofiles.open(full_dest_path, "wb") as dst,
            ):
                await dst.write(await src.read())
            return True
        except Exception:
            return False

    async def aget_signed_url(
        self,
        file_path: str,
        expiration: int = 3600,
        force_inline: bool = False,
        use_internal_endpoint: bool = False,
    ) -> Optional[str]:
        try:
            clean_key = file_path.lstrip("/")
            full_path = self.resolve_safe_path(clean_key)
            if not full_path.exists():
                return None
            expires_at = int(time.time()) + int(expiration)
            sig = self.sign_path("GET", clean_key, expires_at)
            inline_param = "1" if force_inline else "0"
            prefix = os.getenv("BACKEND_API_ENDPOINT", "") if use_internal_endpoint else ""
            return (
                f"{prefix}/api/v1/veltrix/storage/object/{quote(clean_key)}"
                f"?expires={expires_at}&sig={sig}&inline={inline_param}"
            )
        except Exception:
            return None

    async def aget_file_metadata(self, file_path: str) -> Optional[Dict[str, Any]]:
        try:
            full_path = self.resolve_safe_path(file_path)
            if not full_path.exists():
                return None
            st = full_path.stat()
            return {
                "size": st.st_size,
                "created_at": datetime.fromtimestamp(st.st_ctime, tz=UTC).isoformat(),
                "modified_at": datetime.fromtimestamp(st.st_mtime, tz=UTC).isoformat(),
                "etag": f"{st.st_mtime_ns}-{st.st_size}",
            }
        except Exception:
            return None

    async def aget_presigned_put_url(
        self,
        file_path: str,
        expiration: int = 900,
        content_type: str = "text/csv",
        max_size: int = 10_485_760,
    ) -> Optional[str]:
        try:
            clean_key = file_path.lstrip("/")
            self.resolve_safe_path(clean_key)
            expires_at = int(time.time()) + int(expiration)
            sig = self.sign_path("PUT", clean_key, expires_at)
            return (
                f"/api/v1/veltrix/storage/object/{quote(clean_key)}"
                f"?expires={expires_at}&sig={sig}&max_size={max_size}"
            )
        except Exception:
            return None

    async def adownload_file(self, source_path: str, local_path: str) -> bool:
        try:
            full_src = self.resolve_safe_path(source_path)
            if not full_src.exists():
                return False
            os.makedirs(os.path.dirname(os.path.abspath(local_path)), exist_ok=True)
            async with (
                aiofiles.open(full_src, "rb") as src,
                aiofiles.open(local_path, "wb") as dst,
            ):
                await dst.write(await src.read())
            return True
        except Exception:
            return False

    async def acopy_file(self, source_path: str, destination_path: str) -> bool:
        try:
            full_src = self.resolve_safe_path(source_path)
            full_dst = self.resolve_safe_path(destination_path)
            if not full_src.exists():
                return False
            full_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(full_src, full_dst)
            return True
        except Exception:
            return False
