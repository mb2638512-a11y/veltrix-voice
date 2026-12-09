"""VELTRIX AI Multi-Tenant RBAC & Auth Guards."""

from dataclasses import dataclass
from typing import Annotated, Iterable

from fastapi import Depends, HTTPException, status
from sqlalchemy import select

from api.db import db_client
from api.db.models import UserModel
from api.services.auth.depends import get_user_with_selected_organization
from api.veltrix.models import VeltrixWorkspaceMemberModel, VeltrixWorkspaceProfileModel
from api.veltrix.services.billing_engine import ensure_org_wallet_and_profile

ROLE_HIERARCHY = {
    "viewer": 10,
    "billing": 20,
    "operator": 30,
    "admin": 40,
    "owner": 50,
}


@dataclass
class TenantContext:
    user: UserModel
    organization_id: int
    role: str
    workspace_status: str
    workspace_name: str


async def get_tenant_context(
    user: Annotated[UserModel, Depends(get_user_with_selected_organization)],
) -> TenantContext:
    """Resolve authenticated user, enforce organization membership, and bootstrap VELTRIX workspace."""
    org_id = user.selected_organization_id
    if not org_id:
        raise HTTPException(status_code=400, detail="No active workspace selected.")

    is_member = await db_client.is_user_member_of_organization(
        user_id=user.id, organization_id=org_id
    )
    if not is_member and not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not a member of this workspace.",
        )

    async with db_client.async_session() as session:
        async with session.begin():
            profile, _ = await ensure_org_wallet_and_profile(
                session,
                organization_id=org_id,
                owner_user_id=user.id,
            )
            mem_res = await session.execute(
                select(VeltrixWorkspaceMemberModel).where(
                    VeltrixWorkspaceMemberModel.organization_id == org_id,
                    VeltrixWorkspaceMemberModel.user_id == user.id,
                )
            )
            member = mem_res.scalar_one_or_none()
            if member is None:
                # First-time link for existing Dograh org user -> owner
                count_res = await session.execute(
                    select(VeltrixWorkspaceMemberModel).where(
                        VeltrixWorkspaceMemberModel.organization_id == org_id
                    )
                )
                default_role = "owner" if count_res.first() is None else "operator"
                member = VeltrixWorkspaceMemberModel(
                    organization_id=org_id,
                    user_id=user.id,
                    role=default_role,
                    status="active",
                )
                session.add(member)
                await session.flush()

            if member.status != "active" and not user.is_superuser:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your membership in this workspace is suspended.",
                )

            if profile.status == "suspended" and not user.is_superuser:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Workspace '{profile.name}' is currently suspended: {profile.suspension_reason or 'Contact VELTRIX Support.'}",
                )

            return TenantContext(
                user=user,
                organization_id=org_id,
                role="owner" if user.is_superuser else member.role,
                workspace_status=profile.status,
                workspace_name=profile.name,
            )


def require_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    async def _dep(ctx: Annotated[TenantContext, Depends(get_tenant_context)]) -> TenantContext:
        if ctx.user.is_superuser or ctx.role in allowed:
            return ctx
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient workspace permissions. Required role: {', '.join(sorted(allowed))}.",
        )

    return _dep
