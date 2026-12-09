"""VELTRIX AI Public Pricing, Password Reset, and Local Storage Routes."""

import hashlib
import mimetypes
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Dict, Optional

import aiofiles
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update

from api.db import db_client
from api.db.models import UserModel
from api.services.auth.depends import get_user
from api.services.filesystem.local import LocalFileSystem
from api.services.storage import storage_fs
from api.utils.auth import hash_password
from api.veltrix.models import VeltrixAuditLogModel, VeltrixPasswordResetTokenModel
from api.veltrix.payments.adapter import list_payment_gateways
from api.veltrix.security import enforce_rate_limit
from api.veltrix.services.billing_engine import (
    calculate_call_pricing,
    ensure_pricing_config,
    millicents_to_usd,
)
from api.veltrix.services.voice_simulator import get_livekit_status
from api.veltrix.templates.catalog import (
    BUSINESS_TEMPLATES,
    SUPPORTED_LANGUAGES,
    SUPPORTED_VOICES,
)

router = APIRouter(prefix="/veltrix", tags=["veltrix-public"])


@router.get("/catalog")
async def get_veltrix_public_catalog() -> Dict[str, Any]:
    """Return public pricing, business templates, languages, voices, and gateway capabilities."""
    async with db_client.async_session() as session:
        async with session.begin():
            pricing = await ensure_pricing_config(session)
            sample_web = calculate_call_pricing(
                duration_seconds=60,
                pricing=pricing,
                llm_provider="openai",
                stt_provider="deepgram",
                tts_provider="elevenlabs",
                telephony_provider="web",
            )
            sample_tel = calculate_call_pricing(
                duration_seconds=60,
                pricing=pricing,
                llm_provider="openai",
                stt_provider="deepgram",
                tts_provider="elevenlabs",
                telephony_provider="twilio",
            )
            sample_econ = calculate_call_pricing(
                duration_seconds=60,
                pricing=pricing,
                llm_provider="groq",
                stt_provider="deepgram",
                tts_provider="deepgram",
                telephony_provider="telnyx",
            )
            return {
                "platform": {
                    "name": "VELTRIX AI",
                    "positioning": "AI Voice Automation Platform",
                    "version": "2.0.0",
                },
                "pricing": {
                    "currency": pricing.currency,
                    "starter_credit_usd": millicents_to_usd(pricing.starter_credit_millicents),
                    "platform_fee_per_min_usd": millicents_to_usd(
                        pricing.platform_fee_per_min_millicents
                    ),
                    "markup_percent": pricing.markup_percent,
                    "minimum_call_seconds": pricing.minimum_call_seconds,
                    "billing_increment_seconds": pricing.billing_increment_seconds,
                    "minimum_balance_to_start_usd": millicents_to_usd(
                        pricing.minimum_balance_to_start_millicents
                    ),
                    "estimated_rates_per_min_usd": {
                        "economy_telephony": sample_econ.effective_per_min_usd,
                        "standard_telephony": sample_tel.effective_per_min_usd,
                        "browser_webrtc": sample_web.effective_per_min_usd,
                    },
                },
                "templates": BUSINESS_TEMPLATES,
                "languages": SUPPORTED_LANGUAGES,
                "voices": SUPPORTED_VOICES,
                "payment_gateways": list_payment_gateways(),
                "livekit": get_livekit_status(),
            }


class PasswordResetRequestPayload(BaseModel):
    email: EmailStr


class PasswordResetConfirmPayload(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/auth/password-reset/request")
async def request_password_reset(
    payload: PasswordResetRequestPayload, request: Request
) -> Dict[str, Any]:
    enforce_rate_limit(request, scope="password_reset_request", limit=8, window_seconds=300)
    normalized_email = payload.email.strip().lower()
    raw_token: Optional[str] = None

    async with db_client.async_session() as session:
        async with session.begin():
            user_res = await session.execute(
                select(UserModel).where(UserModel.email.ilike(normalized_email))
            )
            user = user_res.scalar_one_or_none()
            if user is not None:
                raw_token = f"vx_rst_{secrets.token_urlsafe(32)}"
                token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
                expires_at = datetime.now(UTC) + timedelta(minutes=30)
                client_ip = (
                    request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                    or (request.client.host if request.client else None)
                )
                session.add(
                    VeltrixPasswordResetTokenModel(
                        user_id=user.id,
                        token_hash=token_hash,
                        expires_at=expires_at,
                        request_ip=client_ip,
                    )
                )
                session.add(
                    VeltrixAuditLogModel(
                        organization_id=user.selected_organization_id,
                        actor_user_id=user.id,
                        actor_email=user.email,
                        action="auth.password_reset_requested",
                        target_type="user",
                        target_id=str(user.id),
                        ip_address=client_ip,
                        details={"expires_in_minutes": 30},
                    )
                )

    env_mode = os.getenv("ENVIRONMENT", "local").lower()
    smtp_configured = bool(os.getenv("SMTP_HOST"))
    resp: Dict[str, Any] = {
        "ok": True,
        "message": "If an account exists for this email, password reset instructions have been issued.",
        "smtp_configured": smtp_configured,
    }
    # In local/test deployments without SMTP configured, surface dev_reset_token explicitly so local operators & automated tests can complete reset
    if raw_token and env_mode in {"local", "test", "development"} and not smtp_configured:
        resp["dev_reset_token"] = raw_token
    return resp


@router.post("/auth/password-reset/confirm")
async def confirm_password_reset(
    payload: PasswordResetConfirmPayload, request: Request
) -> Dict[str, Any]:
    enforce_rate_limit(request, scope="password_reset_confirm", limit=10, window_seconds=300)
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    now = datetime.now(UTC)

    async with db_client.async_session() as session:
        async with session.begin():
            tok_res = await session.execute(
                select(VeltrixPasswordResetTokenModel)
                .where(VeltrixPasswordResetTokenModel.token_hash == token_hash)
                .with_for_update()
            )
            reset_row = tok_res.scalar_one_or_none()
            if (
                reset_row is None
                or reset_row.used_at is not None
                or reset_row.expires_at < now
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid or expired password reset token.",
                )

            user_res = await session.execute(
                select(UserModel).where(UserModel.id == reset_row.user_id)
            )
            user = user_res.scalar_one_or_none()
            if user is None:
                raise HTTPException(status_code=404, detail="Account not found.")

            user.password_hash = hash_password(payload.new_password)
            reset_row.used_at = now
            session.add(
                VeltrixAuditLogModel(
                    organization_id=user.selected_organization_id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="auth.password_reset_completed",
                    target_type="user",
                    target_id=str(user.id),
                    details={"token_id": reset_row.id},
                )
            )

    return {"ok": True, "message": "Password updated successfully. You may now sign in."}


@router.get("/storage/object/{object_path:path}")
async def get_local_storage_object(
    object_path: str,
    expires: int = Query(...),
    sig: str = Query(...),
    inline: int = Query(0),
):
    """Serve HMAC-signed local storage artifacts securely without path traversal."""
    if not isinstance(storage_fs, LocalFileSystem):
        raise HTTPException(status_code=404, detail="Local storage backend is not active.")
    if not storage_fs.verify_signature("GET", object_path, expires, sig):
        raise HTTPException(status_code=403, detail="Invalid or expired signed URL.")
    try:
        full_path = storage_fs.resolve_safe_path(object_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid object path.")
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Artifact not found.")

    media_type, _ = mimetypes.guess_type(str(full_path))
    disposition = "inline" if inline == 1 else "attachment"
    return FileResponse(
        path=str(full_path),
        media_type=media_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{full_path.name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/storage/object/{object_path:path}")
async def put_local_storage_object(
    object_path: str,
    request: Request,
    expires: int = Query(...),
    sig: str = Query(...),
    max_size: int = Query(10_485_760),
):
    """Handle HMAC-signed presigned PUT uploads in local standalone mode."""
    if not isinstance(storage_fs, LocalFileSystem):
        raise HTTPException(status_code=404, detail="Local storage backend is not active.")
    if not storage_fs.verify_signature("PUT", object_path, expires, sig):
        raise HTTPException(status_code=403, detail="Invalid or expired upload signature.")

    body = await request.body()
    if len(body) > max_size:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds size limit.")

    ok = await storage_fs.acreate_file_from_bytes(object_path, body)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to store uploaded file.")
    return Response(status_code=200)
