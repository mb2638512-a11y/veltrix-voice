"""VELTRIX AI Multi-Tenant Workspace, Team RBAC, Privacy Controls & Notifications Routes."""

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, select

from api.db import db_client
from api.db.models import OrganizationModel, UserModel, organization_users_association
from api.services.auth.depends import get_user
from api.services.organization_bootstrap import ensure_organization_bootstrapped
from api.utils.auth import hash_password
from api.veltrix.deps import TenantContext, get_tenant_context, require_roles
from api.veltrix.models import (
    VeltrixAuditLogModel,
    VeltrixNotificationModel,
    VeltrixWorkspaceMemberModel,
    VeltrixWorkspaceProfileModel,
)
from api.veltrix.services.billing_engine import (
    ensure_org_wallet_and_profile,
    millicents_to_usd,
)

router = APIRouter(prefix="/veltrix/workspaces", tags=["veltrix-workspaces"])


class CreateWorkspacePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    business_type: str = Field(default="general", max_length=64)
    country: str = Field(default="US", max_length=8)
    timezone: str = Field(default="UTC", max_length=64)
    default_language: str = Field(default="en-US", max_length=16)


class UpdateWorkspacePayload(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    business_type: Optional[str] = None
    country: Optional[str] = None
    timezone: Optional[str] = None
    default_language: Optional[str] = None
    recording_enabled: Optional[bool] = None
    pii_redaction_enabled: Optional[bool] = None
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    onboarding_step: Optional[int] = Field(default=None, ge=1, le=8)
    onboarding_completed: Optional[bool] = None


class SwitchWorkspacePayload(BaseModel):
    organization_id: int


class InviteMemberPayload(BaseModel):
    email: EmailStr
    display_name: Optional[str] = Field(default=None, max_length=120)
    role: Literal["admin", "operator", "billing", "viewer"] = "operator"
    temporary_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class UpdateMemberRolePayload(BaseModel):
    role: Literal["admin", "operator", "billing", "viewer"]


def _slugify(name: str, org_id: int) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:36] or "workspace"
    return f"{cleaned}-{org_id}"


@router.get("")
async def list_my_workspaces(
    user: Annotated[UserModel, Depends(get_user)],
) -> Dict[str, Any]:
    """List all workspaces the authenticated user belongs to + current active workspace."""
    async with db_client.async_session() as session:
        async with session.begin():
            # Ensure user's currently selected organization has a VELTRIX profile & wallet
            if user.selected_organization_id:
                await ensure_org_wallet_and_profile(
                    session,
                    organization_id=user.selected_organization_id,
                    owner_user_id=user.id,
                )
                mem_check = await session.execute(
                    select(VeltrixWorkspaceMemberModel).where(
                        VeltrixWorkspaceMemberModel.organization_id
                        == user.selected_organization_id,
                        VeltrixWorkspaceMemberModel.user_id == user.id,
                    )
                )
                if mem_check.scalar_one_or_none() is None:
                    session.add(
                        VeltrixWorkspaceMemberModel(
                            organization_id=user.selected_organization_id,
                            user_id=user.id,
                            role="owner",
                            status="active",
                        )
                    )
                    await session.flush()

            org_ids_res = await session.execute(
                select(organization_users_association.c.organization_id).where(
                    organization_users_association.c.user_id == user.id
                )
            )
            org_ids = [r[0] for r in org_ids_res.fetchall()]
            if user.selected_organization_id and user.selected_organization_id not in org_ids:
                org_ids.append(user.selected_organization_id)

            workspaces = []
            for oid in org_ids:
                profile, wallet = await ensure_org_wallet_and_profile(
                    session, organization_id=oid
                )
                mem_res = await session.execute(
                    select(VeltrixWorkspaceMemberModel).where(
                        VeltrixWorkspaceMemberModel.organization_id == oid,
                        VeltrixWorkspaceMemberModel.user_id == user.id,
                    )
                )
                mem = mem_res.scalar_one_or_none()
                workspaces.append(
                    {
                        "organization_id": oid,
                        "name": profile.name,
                        "slug": profile.slug,
                        "business_type": profile.business_type,
                        "country": profile.country,
                        "timezone": profile.timezone,
                        "default_language": profile.default_language,
                        "status": profile.status,
                        "role": mem.role if mem else ("owner" if user.is_superuser else "member"),
                        "recording_enabled": profile.recording_enabled,
                        "pii_redaction_enabled": profile.pii_redaction_enabled,
                        "retention_days": profile.retention_days,
                        "onboarding_step": profile.onboarding_step,
                        "onboarding_completed": profile.onboarding_completed,
                        "balance_usd": millicents_to_usd(wallet.balance_millicents),
                        "currency": wallet.currency,
                        "is_selected": oid == user.selected_organization_id,
                    }
                )

            return {
                "selected_organization_id": user.selected_organization_id,
                "is_superuser": bool(user.is_superuser),
                "user_email": user.email,
                "workspaces": workspaces,
            }


@router.post("")
async def create_workspace(
    payload: CreateWorkspacePayload,
    user: Annotated[UserModel, Depends(get_user)],
) -> Dict[str, Any]:
    """Create a new isolated multi-tenant workspace for the authenticated customer."""
    org_provider_id = f"org_vx_{uuid.uuid4().hex[:16]}"
    org, _ = await db_client.get_or_create_organization_by_provider_id(
        org_provider_id=org_provider_id, user_id=user.id
    )
    await db_client.add_user_to_organization(user.id, org.id)
    await db_client.update_user_selected_organization(user.id, org.id)
    await ensure_organization_bootstrapped(org.id, created_by=user.provider_id)

    async with db_client.async_session() as session:
        async with session.begin():
            profile, wallet = await ensure_org_wallet_and_profile(
                session,
                organization_id=org.id,
                workspace_name=payload.name,
                owner_user_id=user.id,
            )
            profile.name = payload.name.strip()
            profile.slug = _slugify(payload.name, org.id)
            profile.business_type = payload.business_type
            profile.country = payload.country
            profile.timezone = payload.timezone
            profile.default_language = payload.default_language

            session.add(
                VeltrixWorkspaceMemberModel(
                    organization_id=org.id,
                    user_id=user.id,
                    role="owner",
                    status="active",
                )
            )
            session.add(
                VeltrixAuditLogModel(
                    organization_id=org.id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="workspace.created",
                    target_type="organization",
                    target_id=str(org.id),
                    details={"name": profile.name, "business_type": profile.business_type},
                )
            )
            return {
                "organization_id": org.id,
                "name": profile.name,
                "slug": profile.slug,
                "balance_usd": millicents_to_usd(wallet.balance_millicents),
            }


@router.post("/switch")
async def switch_workspace(
    payload: SwitchWorkspacePayload,
    user: Annotated[UserModel, Depends(get_user)],
) -> Dict[str, Any]:
    """Switch active workspace after strictly verifying tenant membership."""
    is_member = await db_client.is_user_member_of_organization(
        user_id=user.id, organization_id=payload.organization_id
    )
    if not is_member and not user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Access denied: you do not belong to the requested workspace.",
        )
    await db_client.update_user_selected_organization(user.id, payload.organization_id)
    return {"ok": True, "selected_organization_id": payload.organization_id}


@router.get("/current")
async def get_current_workspace(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            profile, wallet = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )
            notif_res = await session.execute(
                select(VeltrixNotificationModel)
                .where(VeltrixNotificationModel.organization_id == ctx.organization_id)
                .order_by(desc(VeltrixNotificationModel.created_at))
                .limit(15)
            )
            notifications = [
                {
                    "id": n.id,
                    "severity": n.severity,
                    "title": n.title,
                    "message": n.message,
                    "is_read": n.is_read,
                    "action_url": n.action_url,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notif_res.scalars().all()
            ]
            return {
                "organization_id": ctx.organization_id,
                "name": profile.name,
                "slug": profile.slug,
                "business_type": profile.business_type,
                "country": profile.country,
                "timezone": profile.timezone,
                "default_language": profile.default_language,
                "status": profile.status,
                "suspension_reason": profile.suspension_reason,
                "recording_enabled": profile.recording_enabled,
                "pii_redaction_enabled": profile.pii_redaction_enabled,
                "retention_days": profile.retention_days,
                "onboarding_step": profile.onboarding_step,
                "onboarding_completed": profile.onboarding_completed,
                "role": ctx.role,
                "is_superuser": bool(ctx.user.is_superuser),
                "wallet": {
                    "balance_usd": millicents_to_usd(wallet.balance_millicents),
                    "low_balance_threshold_usd": millicents_to_usd(
                        wallet.low_balance_threshold_millicents
                    ),
                    "low_balance_alert_active": wallet.low_balance_alert_active,
                    "auto_stop_on_zero": wallet.auto_stop_on_zero,
                    "currency": wallet.currency,
                },
                "notifications": notifications,
            }


@router.patch("/current")
async def update_current_workspace(
    payload: UpdateWorkspacePayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            profile, _ = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )
            changed: Dict[str, Any] = {}
            for field in (
                "name",
                "business_type",
                "country",
                "timezone",
                "default_language",
                "recording_enabled",
                "pii_redaction_enabled",
                "retention_days",
                "onboarding_step",
                "onboarding_completed",
            ):
                val = getattr(payload, field)
                if val is not None:
                    # Privacy & retention settings require owner/admin
                    if field in {
                        "recording_enabled",
                        "pii_redaction_enabled",
                        "retention_days",
                    } and ctx.role not in {"owner", "admin"} and not ctx.user.is_superuser:
                        raise HTTPException(
                            status_code=403,
                            detail="Only workspace owners or admins can modify privacy and retention policies.",
                        )
                    setattr(profile, field, val)
                    changed[field] = val

            if changed:
                profile.updated_at = datetime.now(UTC)
                session.add(
                    VeltrixAuditLogModel(
                        organization_id=ctx.organization_id,
                        actor_user_id=ctx.user.id,
                        actor_email=ctx.user.email,
                        action="workspace.updated",
                        target_type="organization",
                        target_id=str(ctx.organization_id),
                        details=changed,
                    )
                )

            return {
                "ok": True,
                "organization_id": ctx.organization_id,
                "name": profile.name,
                "recording_enabled": profile.recording_enabled,
                "pii_redaction_enabled": profile.pii_redaction_enabled,
                "retention_days": profile.retention_days,
                "onboarding_step": profile.onboarding_step,
                "onboarding_completed": profile.onboarding_completed,
            }


@router.get("/current/members")
async def list_workspace_members(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        res = await session.execute(
            select(VeltrixWorkspaceMemberModel, UserModel)
            .join(UserModel, UserModel.id == VeltrixWorkspaceMemberModel.user_id)
            .where(VeltrixWorkspaceMemberModel.organization_id == ctx.organization_id)
            .order_by(VeltrixWorkspaceMemberModel.created_at.asc())
        )
        members = [
            {
                "id": m.id,
                "user_id": u.id,
                "email": u.email,
                "display_name": m.display_name or (u.email.split("@")[0] if u.email else f"User {u.id}"),
                "role": m.role,
                "status": m.status,
                "created_at": m.created_at.isoformat(),
            }
            for m, u in res.all()
        ]
        return {"members": members}


@router.post("/current/members")
async def add_workspace_member(
    payload: InviteMemberPayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin"]))],
) -> Dict[str, Any]:
    email_norm = payload.email.strip().lower()
    target_user = await db_client.get_user_by_email(email_norm)
    created_new_user = False
    if target_user is None:
        temp_pw = payload.temporary_password or f"Vx!{uuid.uuid4().hex[:12]}"
        target_user = await db_client.create_user_with_email(
            email=email_norm,
            password_hash=hash_password(temp_pw),
            name=payload.display_name or email_norm.split("@")[0],
        )
        created_new_user = True

    await db_client.add_user_to_organization(target_user.id, ctx.organization_id)
    if not target_user.selected_organization_id:
        await db_client.update_user_selected_organization(
            target_user.id, ctx.organization_id
        )

    async with db_client.async_session() as session:
        async with session.begin():
            existing_res = await session.execute(
                select(VeltrixWorkspaceMemberModel).where(
                    VeltrixWorkspaceMemberModel.organization_id == ctx.organization_id,
                    VeltrixWorkspaceMemberModel.user_id == target_user.id,
                )
            )
            member = existing_res.scalar_one_or_none()
            if member is not None:
                member.role = payload.role
                member.status = "active"
                if payload.display_name:
                    member.display_name = payload.display_name
            else:
                member = VeltrixWorkspaceMemberModel(
                    organization_id=ctx.organization_id,
                    user_id=target_user.id,
                    display_name=payload.display_name,
                    role=payload.role,
                    status="active",
                    invited_by_user_id=ctx.user.id,
                )
                session.add(member)

            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="workspace.member_invited",
                    target_type="user",
                    target_id=str(target_user.id),
                    details={"email": email_norm, "role": payload.role},
                )
            )
            await session.flush()
            return {
                "ok": True,
                "user_id": target_user.id,
                "email": email_norm,
                "role": member.role,
                "created_new_user": created_new_user,
            }


@router.patch("/current/members/{member_id}")
async def update_workspace_member_role(
    member_id: int,
    payload: UpdateMemberRolePayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            res = await session.execute(
                select(VeltrixWorkspaceMemberModel).where(
                    VeltrixWorkspaceMemberModel.id == member_id,
                    VeltrixWorkspaceMemberModel.organization_id == ctx.organization_id,
                )
            )
            member = res.scalar_one_or_none()
            if member is None:
                raise HTTPException(status_code=404, detail="Workspace member not found.")
            if member.role == "owner":
                raise HTTPException(
                    status_code=400, detail="Primary workspace owner role cannot be downgraded."
                )
            member.role = payload.role
            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="workspace.member_role_updated",
                    target_type="workspace_member",
                    target_id=str(member.id),
                    details={"new_role": payload.role},
                )
            )
            return {"ok": True, "member_id": member.id, "role": member.role}


@router.post("/current/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: int,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            res = await session.execute(
                select(VeltrixNotificationModel).where(
                    VeltrixNotificationModel.id == notification_id,
                    VeltrixNotificationModel.organization_id == ctx.organization_id,
                )
            )
            notif = res.scalar_one_or_none()
            if notif is None:
                raise HTTPException(status_code=404, detail="Notification not found.")
            notif.is_read = True
            return {"ok": True}


@router.get("/current/audit-logs")
async def list_workspace_audit_logs(
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        res = await session.execute(
            select(VeltrixAuditLogModel)
            .where(VeltrixAuditLogModel.organization_id == ctx.organization_id)
            .order_by(desc(VeltrixAuditLogModel.created_at))
            .limit(100)
        )
        return {
            "audit_logs": [
                {
                    "id": row.id,
                    "actor_email": row.actor_email,
                    "action": row.action,
                    "target_type": row.target_type,
                    "target_id": row.target_id,
                    "details": row.details,
                    "created_at": row.created_at.isoformat(),
                }
                for row in res.scalars().all()
            ]
        }
