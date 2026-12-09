"""VELTRIX AI Super-Admin SaaS Console Routes.

Strictly protected by `Depends(get_superuser)`. Every mutating action writes an
immutable `VeltrixAuditLogModel` record.
"""

import os
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from api.db import db_client
from api.db.models import (
    OrganizationModel,
    TelephonyPhoneNumberModel,
    UserModel,
    WorkflowModel,
    WorkflowRunModel,
)
from api.services.auth.depends import get_superuser
from api.veltrix.models import (
    VeltrixAuditLogModel,
    VeltrixLedgerEntryModel,
    VeltrixNotificationModel,
    VeltrixPaymentOrderModel,
    VeltrixPricingConfigModel,
    VeltrixUsageRecordModel,
    VeltrixWalletModel,
    VeltrixWorkspaceMemberModel,
    VeltrixWorkspaceProfileModel,
)
from api.veltrix.payments.adapter import list_payment_gateways
from api.veltrix.services.billing_engine import (
    apply_wallet_mutation_locked,
    ensure_org_wallet_and_profile,
    ensure_pricing_config,
    millicents_to_usd,
    usd_to_millicents,
)
from api.veltrix.services.voice_simulator import get_livekit_status

router = APIRouter(prefix="/veltrix/admin", tags=["veltrix-superadmin"])

_BOOT_TIME = time.time()


class SuspendWorkspacePayload(BaseModel):
    status: Literal["active", "suspended"]
    reason: Optional[str] = Field(default=None, max_length=500)


class AdminWalletAdjustmentPayload(BaseModel):
    entry_type: Literal["refund", "admin_adjustment"]
    amount_usd: float = Field(gt=-50_000.0, lt=50_000.0)
    reason: str = Field(min_length=4, max_length=500)
    idempotency_key: Optional[str] = None


class AdminPricingUpdatePayload(BaseModel):
    platform_fee_per_min_usd: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    markup_percent: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    minimum_call_seconds: Optional[int] = Field(default=None, ge=1, le=300)
    billing_increment_seconds: Optional[int] = Field(default=None, ge=1, le=60)
    starter_credit_usd: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    minimum_balance_to_start_usd: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    provider_rates_per_min_usd: Optional[Dict[str, float]] = None
    provider_catalog: Optional[Dict[str, Any]] = None


class AdminDisputeResolutionPayload(BaseModel):
    resolution: Literal["open", "won", "lost", "refunded"]
    notes: str = Field(min_length=3, max_length=1000)


@router.get("/overview")
async def get_admin_platform_overview(
    admin_user: Annotated[UserModel, Depends(get_superuser)],
) -> Dict[str, Any]:
    """Platform-wide revenue, provider operating costs, net margin, workspaces, health & audit logs."""
    _ = admin_user
    async with db_client.async_session() as session:
        async with session.begin():
            pricing = await ensure_pricing_config(session)

            # Financial aggregates
            rev_res = await session.execute(
                select(
                    func.count(VeltrixUsageRecordModel.id),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.billed_minutes), 0.0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.provider_cost_millicents), 0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.markup_millicents), 0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.platform_fee_millicents), 0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.total_charge_millicents), 0),
                )
            )
            (
                billed_calls,
                billed_mins,
                prov_cost_mc,
                markup_mc,
                plat_fee_mc,
                gross_rev_mc,
            ) = rev_res.one()

            wallet_agg = await session.execute(
                select(
                    func.coalesce(func.sum(VeltrixWalletModel.balance_millicents), 0),
                    func.coalesce(func.sum(VeltrixWalletModel.total_topped_up_millicents), 0),
                    func.coalesce(func.sum(VeltrixWalletModel.total_refunded_millicents), 0),
                )
            )
            liability_mc, total_topup_mc, total_refund_mc = wallet_agg.one()

            users_count = await session.scalar(select(func.count(UserModel.id))) or 0
            orgs_count = await session.scalar(select(func.count(OrganizationModel.id))) or 0
            agents_count = await session.scalar(select(func.count(WorkflowModel.id))) or 0
            runs_count = await session.scalar(select(func.count(WorkflowRunModel.id))) or 0
            phones_count = (
                await session.scalar(select(func.count(TelephonyPhoneNumberModel.id))) or 0
            )

            # Ensure all orgs have profiles/wallets for clean listing
            orgs = (
                await session.execute(
                    select(OrganizationModel).order_by(desc(OrganizationModel.created_at)).limit(100)
                )
            ).scalars().all()
            workspaces_list = []
            for org in orgs:
                prof, wal = await ensure_org_wallet_and_profile(
                    session, organization_id=org.id, grant_starter_credit=False
                )
                wf_cnt = (
                    await session.scalar(
                        select(func.count(WorkflowModel.id)).where(
                            WorkflowModel.organization_id == org.id
                        )
                    )
                    or 0
                )
                mem_cnt = (
                    await session.scalar(
                        select(func.count(VeltrixWorkspaceMemberModel.id)).where(
                            VeltrixWorkspaceMemberModel.organization_id == org.id
                        )
                    )
                    or 0
                )
                workspaces_list.append(
                    {
                        "organization_id": org.id,
                        "name": prof.name,
                        "slug": prof.slug,
                        "business_type": prof.business_type,
                        "country": prof.country,
                        "status": prof.status,
                        "suspension_reason": prof.suspension_reason,
                        "agents_count": int(wf_cnt),
                        "members_count": int(mem_cnt),
                        "balance_usd": millicents_to_usd(wal.balance_millicents),
                        "total_debited_usd": millicents_to_usd(wal.total_debited_millicents),
                        "created_at": org.created_at.isoformat() if org.created_at else None,
                    }
                )

            ledger_tail = (
                await session.execute(
                    select(VeltrixLedgerEntryModel)
                    .order_by(desc(VeltrixLedgerEntryModel.created_at))
                    .limit(40)
                )
            ).scalars().all()

            orders_tail = (
                await session.execute(
                    select(VeltrixPaymentOrderModel)
                    .order_by(desc(VeltrixPaymentOrderModel.created_at))
                    .limit(30)
                )
            ).scalars().all()

            audits_tail = (
                await session.execute(
                    select(VeltrixAuditLogModel)
                    .order_by(desc(VeltrixAuditLogModel.created_at))
                    .limit(40)
                )
            ).scalars().all()

            agents_tail = (
                await session.execute(
                    select(WorkflowModel, VeltrixWorkspaceProfileModel.name)
                    .outerjoin(
                        VeltrixWorkspaceProfileModel,
                        VeltrixWorkspaceProfileModel.organization_id == WorkflowModel.organization_id,
                    )
                    .order_by(desc(WorkflowModel.created_at))
                    .limit(50)
                )
            ).all()

            runs_by_wf = {
                wid: int(cnt)
                for wid, cnt in (
                    await session.execute(
                        select(WorkflowRunModel.workflow_id, func.count(WorkflowRunModel.id)).group_by(
                            WorkflowRunModel.workflow_id
                        )
                    )
                ).all()
            }

            net_margin_mc = int(gross_rev_mc or 0) - int(prov_cost_mc or 0)

            return {
                "metrics": {
                    "total_users": int(users_count),
                    "total_workspaces": int(orgs_count),
                    "total_agents": int(agents_count),
                    "total_call_runs": int(runs_count),
                    "total_phone_numbers": int(phones_count),
                    "billed_calls": int(billed_calls or 0),
                    "billed_minutes": round(float(billed_mins or 0.0), 2),
                    "gross_usage_revenue_usd": millicents_to_usd(int(gross_rev_mc or 0)),
                    "provider_operating_cost_usd": millicents_to_usd(int(prov_cost_mc or 0)),
                    "markup_revenue_usd": millicents_to_usd(int(markup_mc or 0)),
                    "platform_fee_revenue_usd": millicents_to_usd(int(plat_fee_mc or 0)),
                    "net_operating_margin_usd": millicents_to_usd(net_margin_mc),
                    "wallet_topups_usd": millicents_to_usd(int(total_topup_mc or 0)),
                    "wallet_refunds_usd": millicents_to_usd(int(total_refund_mc or 0)),
                    "prepaid_wallet_liability_usd": millicents_to_usd(int(liability_mc or 0)),
                },
                "health": {
                    "status": "healthy",
                    "uptime_seconds": int(time.time() - _BOOT_TIME),
                    "database": "connected (PostgreSQL)",
                    "storage_backend": os.getenv("STORAGE_BACKEND", "minio"),
                    "payment_gateways": list_payment_gateways(),
                    "livekit": get_livekit_status(),
                },
                "pricing": {
                    "currency": pricing.currency,
                    "platform_fee_per_min_usd": millicents_to_usd(
                        pricing.platform_fee_per_min_millicents
                    ),
                    "markup_percent": pricing.markup_percent,
                    "minimum_call_seconds": pricing.minimum_call_seconds,
                    "billing_increment_seconds": pricing.billing_increment_seconds,
                    "starter_credit_usd": millicents_to_usd(pricing.starter_credit_millicents),
                    "minimum_balance_to_start_usd": millicents_to_usd(
                        pricing.minimum_balance_to_start_millicents
                    ),
                    "provider_rates_per_min_usd": {
                        k: millicents_to_usd(int(v))
                        for k, v in (pricing.provider_rates_per_min_millicents or {}).items()
                    },
                    "provider_catalog": pricing.provider_catalog or {},
                },
                "workspaces": workspaces_list,
                "agents": [
                    {
                        "id": wf.id,
                        "name": wf.name,
                        "organization_id": wf.organization_id,
                        "workspace_name": ws_name or f"Workspace {wf.organization_id}",
                        "status": wf.status,
                        "total_runs": runs_by_wf.get(wf.id, 0),
                        "created_at": wf.created_at.isoformat() if wf.created_at else None,
                    }
                    for wf, ws_name in agents_tail
                ],
                "ledger": [
                    {
                        "id": l.id,
                        "organization_id": l.organization_id,
                        "entry_type": l.entry_type,
                        "delta_usd": millicents_to_usd(l.delta_millicents),
                        "balance_after_usd": millicents_to_usd(l.balance_after_millicents),
                        "description": l.description,
                        "created_at": l.created_at.isoformat(),
                    }
                    for l in ledger_tail
                ],
                "payment_orders": [
                    {
                        "id": o.id,
                        "order_uuid": o.order_uuid,
                        "organization_id": o.organization_id,
                        "invoice_number": o.invoice_number,
                        "gateway": o.gateway,
                        "amount_usd": millicents_to_usd(o.amount_millicents),
                        "status": o.status,
                        "dispute_status": o.dispute_status,
                        "dispute_notes": o.dispute_notes,
                        "created_at": o.created_at.isoformat(),
                    }
                    for o in orders_tail
                ],
                "audit_logs": [
                    {
                        "id": a.id,
                        "organization_id": a.organization_id,
                        "actor_email": a.actor_email,
                        "action": a.action,
                        "target_type": a.target_type,
                        "target_id": a.target_id,
                        "details": a.details,
                        "created_at": a.created_at.isoformat(),
                    }
                    for a in audits_tail
                ],
            }


@router.patch("/workspaces/{organization_id}/status")
async def set_workspace_suspension_status(
    organization_id: int,
    payload: SuspendWorkspacePayload,
    admin_user: Annotated[UserModel, Depends(get_superuser)],
) -> Dict[str, Any]:
    """Suspend or reactivate a customer workspace with audited reason & notification."""
    async with db_client.async_session() as session:
        async with session.begin():
            profile, _ = await ensure_org_wallet_and_profile(
                session, organization_id=organization_id, grant_starter_credit=False
            )
            profile.status = payload.status
            profile.suspension_reason = (
                payload.reason if payload.status == "suspended" else None
            )
            profile.updated_at = datetime.now(UTC)

            session.add(
                VeltrixNotificationModel(
                    organization_id=organization_id,
                    severity="critical" if payload.status == "suspended" else "info",
                    title=(
                        "Workspace Suspended"
                        if payload.status == "suspended"
                        else "Workspace Reactivated"
                    ),
                    message=(
                        f"Your workspace status was updated to '{payload.status}'. "
                        f"{payload.reason or ''}".strip()
                    ),
                )
            )
            session.add(
                VeltrixAuditLogModel(
                    organization_id=organization_id,
                    actor_user_id=admin_user.id,
                    actor_email=admin_user.email,
                    action=f"admin.workspace_{payload.status}",
                    target_type="organization",
                    target_id=str(organization_id),
                    details={"status": payload.status, "reason": payload.reason},
                )
            )
            return {
                "ok": True,
                "organization_id": organization_id,
                "status": profile.status,
                "suspension_reason": profile.suspension_reason,
            }


@router.post("/workspaces/{organization_id}/wallet-adjust")
async def admin_adjust_or_refund_wallet(
    organization_id: int,
    payload: AdminWalletAdjustmentPayload,
    admin_user: Annotated[UserModel, Depends(get_superuser)],
) -> Dict[str, Any]:
    """Audited super-admin refund or manual credit/debit adjustment."""
    delta_mc = usd_to_millicents(payload.amount_usd)
    if delta_mc == 0:
        raise HTTPException(status_code=400, detail="Adjustment amount cannot be zero.")
    if payload.entry_type == "refund" and delta_mc < 0:
        raise HTTPException(status_code=400, detail="Refund amount must be positive.")

    idem = payload.idempotency_key or f"admin_{payload.entry_type}:{organization_id}:{uuid.uuid4().hex}"

    async with db_client.async_session() as session:
        async with session.begin():
            entry, wallet, created = await apply_wallet_mutation_locked(
                session,
                organization_id=organization_id,
                entry_type=payload.entry_type,
                delta_millicents=delta_mc,
                idempotency_key=idem,
                description=f"Admin {payload.entry_type.replace('_', ' ').title()}: {payload.reason}",
                reference_type="admin_action",
                reference_id=str(admin_user.id),
                actor_user_id=admin_user.id,
                actor_email=admin_user.email,
                metadata_json={"reason": payload.reason},
                allow_negative_balance=True,
            )
            return {
                "ok": True,
                "created": created,
                "ledger_entry_id": entry.id,
                "balance_usd": millicents_to_usd(wallet.balance_millicents),
            }


@router.put("/pricing")
async def update_platform_pricing_and_providers(
    payload: AdminPricingUpdatePayload,
    admin_user: Annotated[UserModel, Depends(get_superuser)],
) -> Dict[str, Any]:
    """Configure VELTRIX per-minute platform fee, markup %, starter credit, provider base costs & provider catalog."""
    async with db_client.async_session() as session:
        async with session.begin():
            pricing = await ensure_pricing_config(session)
            changes: Dict[str, Any] = {}

            if payload.platform_fee_per_min_usd is not None:
                pricing.platform_fee_per_min_millicents = usd_to_millicents(
                    payload.platform_fee_per_min_usd
                )
                changes["platform_fee_per_min_usd"] = payload.platform_fee_per_min_usd
            if payload.markup_percent is not None:
                pricing.markup_percent = float(payload.markup_percent)
                changes["markup_percent"] = payload.markup_percent
            if payload.minimum_call_seconds is not None:
                pricing.minimum_call_seconds = payload.minimum_call_seconds
                changes["minimum_call_seconds"] = payload.minimum_call_seconds
            if payload.billing_increment_seconds is not None:
                pricing.billing_increment_seconds = payload.billing_increment_seconds
                changes["billing_increment_seconds"] = payload.billing_increment_seconds
            if payload.starter_credit_usd is not None:
                pricing.starter_credit_millicents = usd_to_millicents(
                    payload.starter_credit_usd
                )
                changes["starter_credit_usd"] = payload.starter_credit_usd
            if payload.minimum_balance_to_start_usd is not None:
                pricing.minimum_balance_to_start_millicents = usd_to_millicents(
                    payload.minimum_balance_to_start_usd
                )
                changes["minimum_balance_to_start_usd"] = payload.minimum_balance_to_start_usd

            if payload.provider_rates_per_min_usd is not None:
                updated_rates = dict(pricing.provider_rates_per_min_millicents or {})
                for k, v in payload.provider_rates_per_min_usd.items():
                    updated_rates[k] = usd_to_millicents(max(0.0, float(v)))
                pricing.provider_rates_per_min_millicents = updated_rates
                changes["provider_rates_updated"] = list(payload.provider_rates_per_min_usd.keys())

            if payload.provider_catalog is not None:
                pricing.provider_catalog = payload.provider_catalog
                changes["provider_catalog_updated"] = True

            pricing.updated_by_user_id = admin_user.id
            pricing.updated_at = datetime.now(UTC)

            session.add(
                VeltrixAuditLogModel(
                    organization_id=None,
                    actor_user_id=admin_user.id,
                    actor_email=admin_user.email,
                    action="admin.pricing_updated",
                    target_type="pricing_config",
                    target_id="default",
                    details=changes,
                )
            )
            return {"ok": True, "updated": changes}


@router.patch("/payment-orders/{order_uuid}/dispute")
async def manage_payment_dispute(
    order_uuid: str,
    payload: AdminDisputeResolutionPayload,
    admin_user: Annotated[UserModel, Depends(get_superuser)],
) -> Dict[str, Any]:
    """Manage payment disputes and hold/release adjustments."""
    async with db_client.async_session() as session:
        async with session.begin():
            res = await session.execute(
                select(VeltrixPaymentOrderModel)
                .where(VeltrixPaymentOrderModel.order_uuid == order_uuid)
                .with_for_update()
            )
            order = res.scalar_one_or_none()
            if order is None:
                raise HTTPException(status_code=404, detail="Payment order not found.")

            prev = order.dispute_status
            order.dispute_status = payload.resolution
            order.dispute_notes = payload.notes

            if payload.resolution in {"open", "lost", "refunded"} and prev not in {
                "open",
                "lost",
                "refunded",
            }:
                order.status = "disputed" if payload.resolution != "refunded" else "refunded"
                await apply_wallet_mutation_locked(
                    session,
                    organization_id=order.organization_id,
                    entry_type="dispute_hold",
                    delta_millicents=-order.amount_millicents,
                    idempotency_key=f"admin_dispute_hold:{order.order_uuid}",
                    description=f"Dispute/Refund deduction on {order.invoice_number}: {payload.notes}",
                    reference_type="payment_order",
                    reference_id=order.order_uuid,
                    actor_user_id=admin_user.id,
                    actor_email=admin_user.email,
                    allow_negative_balance=True,
                )
            elif payload.resolution == "won" and prev == "open":
                order.status = "paid"
                await apply_wallet_mutation_locked(
                    session,
                    organization_id=order.organization_id,
                    entry_type="dispute_release",
                    delta_millicents=order.amount_millicents,
                    idempotency_key=f"admin_dispute_release:{order.order_uuid}",
                    description=f"Dispute won & funds restored for {order.invoice_number}",
                    reference_type="payment_order",
                    reference_id=order.order_uuid,
                    actor_user_id=admin_user.id,
                    actor_email=admin_user.email,
                )

            session.add(
                VeltrixAuditLogModel(
                    organization_id=order.organization_id,
                    actor_user_id=admin_user.id,
                    actor_email=admin_user.email,
                    action="admin.dispute_updated",
                    target_type="payment_order",
                    target_id=order.order_uuid,
                    details={"resolution": payload.resolution, "notes": payload.notes},
                )
            )
            return {
                "ok": True,
                "order_uuid": order.order_uuid,
                "status": order.status,
                "dispute_status": order.dispute_status,
            }
