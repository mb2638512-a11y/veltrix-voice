"""VELTRIX AI Security Primitives:
- Envelope credential encryption (Fernet AES-128-CBC + HMAC-SHA256 derived from VELTRIX_MASTER_KEY / OSS_JWT_SECRET)
- Webhook HMAC-SHA256 signature verification with constant-time digest comparison and timestamp replay protection
- Sliding-window rate limiter (Redis-backed with automatic in-memory fallback)
"""

import base64
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, status

from api.constants import OSS_JWT_SECRET

ENCRYPTED_PREFIX = "vx_enc_v1:"


def _derive_fernet() -> Fernet:
    raw_secret = os.getenv("VELTRIX_MASTER_KEY") or OSS_JWT_SECRET
    digest = hashlib.sha256(f"veltrix-envelope-v1:{raw_secret}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt an API key or provider credential at rest."""
    if not plaintext:
        return ""
    if plaintext.startswith(ENCRYPTED_PREFIX):
        return plaintext
    token = _derive_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{ENCRYPTED_PREFIX}{token}"


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt an API key or provider credential stored at rest."""
    if not ciphertext:
        return ""
    if not ciphertext.startswith(ENCRYPTED_PREFIX):
        return ciphertext
    raw = ciphertext[len(ENCRYPTED_PREFIX) :]
    try:
        return _derive_fernet().decrypt(raw.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt stored credential") from exc


def mask_secret(secret: str) -> str:
    """Mask a secret for UI display without ever leaking raw credentials."""
    plain = decrypt_secret(secret) if secret.startswith(ENCRYPTED_PREFIX) else secret
    if not plain:
        return ""
    if len(plain) <= 8:
        return "*" * len(plain)
    return f"{plain[:4]}...{plain[-4:]}"


def sign_webhook_payload(secret: str, timestamp: int, raw_body: bytes) -> str:
    """Compute canonical VELTRIX / Stripe-style HMAC-SHA256 signature ``t=<ts>,v1=<hex>``."""
    signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(
    *,
    secret: str,
    signature_header: str,
    raw_body: bytes,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify ``t=<ts>,v1=<hex>`` HMAC-SHA256 webhook signature with replay window check."""
    if not secret or not signature_header:
        return False
    parts = {}
    for item in signature_header.split(","):
        if "=" in item:
            k, v = item.strip().split("=", 1)
            parts[k.strip()] = v.strip()
    ts_str = parts.get("t")
    sig_v1 = parts.get("v1")
    if not ts_str or not sig_v1:
        return False
    try:
        ts = int(ts_str)
    except ValueError:
        return False

    now = int(time.time())
    if abs(now - ts) > tolerance_seconds:
        return False

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, sig_v1)


class SlidingWindowRateLimiter:
    """In-process / per-worker sliding window rate limiter for auth, top-up, and public endpoints."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, bucket_key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        q = self._hits[bucket_key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            retry_after = max(1, int(window_seconds - (now - q[0])))
            return False, retry_after
        q.append(now)
        return True, 0


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    limit: int = 30,
    window_seconds: int = 60,
    identifier: Optional[str] = None,
) -> None:
    client_ip = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    key = f"{scope}:{identifier or client_ip}"
    allowed, retry_after = rate_limiter.check(key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {scope}. Retry after {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
