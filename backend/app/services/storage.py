from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class SupabaseStorageClient:
    """Lightweight async httpx client for Supabase Storage REST API (no heavy SDK)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return bool(
            self.settings.SUPABASE_URL
            and self.settings.SUPABASE_SERVICE_ROLE_KEY
            and self.settings.SUPABASE_STORAGE_BUCKET
        )

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _base_url(self) -> str:
        return self.settings.SUPABASE_URL.rstrip("/")

    async def upload_bytes(
        self,
        object_path: str,
        data: bytes,
        content_type: str = "image/png",
        upsert: bool = True,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError("Supabase Storage is not configured")

        clean_path = object_path.lstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self._base_url()}/storage/v1/object/{bucket}/{clean_path}"
        headers = self._headers(content_type=content_type)
        headers["x-upsert"] = "true" if upsert else "false"

        async with httpx.AsyncClient(timeout=20.0, trust_env=False) as client:
            resp = await client.post(url, content=data, headers=headers)
            if resp.status_code not in (200, 201):
                logger.error(
                    "Supabase upload failed (%s) for %s: %s",
                    resp.status_code,
                    clean_path,
                    resp.text[:300],
                )
                raise RuntimeError(f"Supabase upload failed with status {resp.status_code}")
            return resp.json()

    async def create_signed_url(
        self,
        object_path: str,
        expires_in: int | None = None,
    ) -> str | None:
        if not self.is_configured:
            return None

        clean_path = object_path.lstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        ttl = expires_in or self.settings.SIGNED_URL_TTL_SECONDS
        url = f"{self._base_url()}/storage/v1/object/sign/{bucket}/{clean_path}"

        try:
            async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
                resp = await client.post(
                    url,
                    json={"expiresIn": ttl},
                    headers=self._headers(content_type="application/json"),
                )
                if resp.status_code != 200:
                    logger.warning(
                        "Failed to sign URL for %s: %s %s",
                        clean_path,
                        resp.status_code,
                        resp.text[:200],
                    )
                    return None
                payload = resp.json()
                signed_part = payload.get("signedURL") or payload.get("signedUrl")
                if not signed_part:
                    return None
                if signed_part.startswith("http"):
                    return signed_part
                if signed_part.startswith("/storage/v1"):
                    return f"{self._base_url()}{signed_part}"
                return f"{self._base_url()}/storage/v1{signed_part}"
        except Exception as exc:
            logger.warning("Signed URL generation error for %s: %s", clean_path, exc)
            return None

    async def download_bytes(self, object_path: str) -> bytes | None:
        if not self.is_configured:
            return None
        clean_path = object_path.lstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self._base_url()}/storage/v1/object/{bucket}/{clean_path}"
        try:
            async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
                resp = await client.get(url, headers=self._headers())
                if resp.status_code != 200:
                    logger.warning("Storage download failed (%s) for %s", resp.status_code, clean_path)
                    return None
                return resp.content
        except Exception as exc:
            logger.warning("Storage download error for %s: %s", clean_path, exc)
            return None

    async def delete_object(self, object_path: str) -> bool:
        if not self.is_configured:
            return False
        clean_path = object_path.lstrip("/")
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self._base_url()}/storage/v1/object/{bucket}"
        try:
            async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
                resp = await client.request(
                    "DELETE",
                    url,
                    json={"prefixes": [clean_path]},
                    headers=self._headers(content_type="application/json"),
                )
                return resp.status_code in (200, 204)
        except Exception as exc:
            logger.warning("Delete object failed for %s: %s", clean_path, exc)
            return False


storage_client = SupabaseStorageClient()
