"""VELTRIX AI Wallet, Pay-As-You-Go Billing, Invoices, Usage CSV Reports & Payment Webhooks Routes."""

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from api.constants import UI_APP_URL
from api.db import db_client
from api.db.models import WorkflowModel
from api.veltrix.deps import TenantContext, get_tenant_context, require_roles
from api.veltrix.models import (
    VeltrixAuditLogModel,
    VeltrixLedgerEntryModel,
    VeltrixPaymentOrderModel,
    VeltrixUsageRecordModel,
    VeltrixWalletModel,
)
from api.veltrix.payments.adapter import (
    assert_no_raw_card_data,
    get_payment_gateway,
    list_payment_gateways,
)
from api.veltrix.security import enforce_rate_limit
from api.veltrix.services.billing_engine import (
    apply_wallet_mutation_locked,
    calculate_call_pricing,
    ensure_org_wallet_and_profile,
    ensure_pricing_config,
    millicents_to_usd,
    usd_to_millicents,
)

router = APIRouter(prefix="/veltrix/billing", tags=["veltrix-billing"])


class WalletSettingsPayload(BaseModel):
    low_balance_threshold_usd: Optional[float] = Field(default=None, ge=0.0, le=50_000.0)
    auto_stop_on_zero: Optional[bool] = None


@router.get("/summary")
async def get_billing_summary(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    """Comprehensive wallet balance, usage totals, pricing rates, ledger tail, and invoices."""
    async with db_client.async_session() as session:
        async with session.begin():
            pricing = await ensure_pricing_config(session)
            _, wallet = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )

            ledger_res = await session.execute(
                select(VeltrixLedgerEntryModel)
                .where(VeltrixLedgerEntryModel.organization_id == ctx.organization_id)
                .order_by(desc(VeltrixLedgerEntryModel.created_at))
                .limit(50)
            )
            ledger_rows = ledger_res.scalars().all()

            usage_res = await session.execute(
                select(VeltrixUsageRecordModel, WorkflowModel.name)
                .outerjoin(
                    WorkflowModel, WorkflowModel.id == VeltrixUsageRecordModel.workflow_id
                )
                .where(VeltrixUsageRecordModel.organization_id == ctx.organization_id)
                .order_by(desc(VeltrixUsageRecordModel.created_at))
                .limit(50)
            )
            usage_rows = usage_res.all()

            orders_res = await session.execute(
                select(VeltrixPaymentOrderModel)
                .where(VeltrixPaymentOrderModel.organization_id == ctx.organization_id)
                .order_by(desc(VeltrixPaymentOrderModel.created_at))
                .limit(30)
            )
            order_rows = orders_res.scalars().all()

            agg_res = await session.execute(
                select(
                    func.count(VeltrixUsageRecordModel.id),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.duration_seconds), 0.0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.billed_minutes), 0.0),
                    func.coalesce(func.sum(VeltrixUsageRecordModel.total_charge_millicents), 0),
                ).where(VeltrixUsageRecordModel.organization_id == ctx.organization_id)
            )
            calls_count, total_sec, total_min, total_charge_mc = agg_res.one()

            std_rate = calculate_call_pricing(
                duration_seconds=60,
                pricing=pricing,
                llm_provider="openai",
                stt_provider="deepgram",
                tts_provider="elevenlabs",
                telephony_provider="twilio",
            )

            return {
                "wallet": {
                    "organization_id": ctx.organization_id,
                    "currency": wallet.currency,
                    "balance_usd": millicents_to_usd(wallet.balance_millicents),
                    "balance_millicents": wallet.balance_millicents,
                    "low_balance_threshold_usd": millicents_to_usd(
                        wallet.low_balance_threshold_millicents
                    ),
                    "low_balance_alert_active": wallet.low_balance_alert_active,
                    "auto_stop_on_zero": wallet.auto_stop_on_zero,
                    "calls_blocked_due_to_balance": bool(
                        wallet.auto_stop_on_zero
                        and wallet.balance_millicents < pricing.minimum_balance_to_start_millicents
                    ),
                    "minimum_balance_to_start_usd": millicents_to_usd(
                        pricing.minimum_balance_to_start_millicents
                    ),
                    "total_topped_up_usd": millicents_to_usd(wallet.total_topped_up_millicents),
                    "total_debited_usd": millicents_to_usd(wallet.total_debited_millicents),
                    "total_refunded_usd": millicents_to_usd(wallet.total_refunded_millicents),
                },
                "pricing": {
                    "currency": pricing.currency,
                    "platform_fee_per_min_usd": millicents_to_usd(
                        pricing.platform_fee_per_min_millicents
                    ),
                    "markup_percent": pricing.markup_percent,
                    "minimum_call_seconds": pricing.minimum_call_seconds,
                    "billing_increment_seconds": pricing.billing_increment_seconds,
                    "standard_voice_per_min_usd": std_rate.effective_per_min_usd,
                    "breakdown": std_rate.breakdown,
                },
                "usage_totals": {
                    "total_calls": int(calls_count or 0),
                    "total_duration_seconds": round(float(total_sec or 0.0), 1),
                    "total_billed_minutes": round(float(total_min or 0.0), 2),
                    "total_spend_usd": millicents_to_usd(int(total_charge_mc or 0)),
                },
                "gateways": list_payment_gateways(),
                "ledger": [
                    {
                        "id": row.id,
                        "entry_type": row.entry_type,
                        "delta_usd": millicents_to_usd(row.delta_millicents),
                        "balance_before_usd": millicents_to_usd(row.balance_before_millicents),
                        "balance_after_usd": millicents_to_usd(row.balance_after_millicents),
                        "currency": row.currency,
                        "description": row.description,
                        "reference_type": row.reference_type,
                        "reference_id": row.reference_id,
                        "idempotency_key": row.idempotency_key,
                        "created_at": row.created_at.isoformat(),
                    }
                    for row in ledger_rows
                ],
                "usage_records": [
                    {
                        "id": u.id,
                        "workflow_id": u.workflow_id,
                        "agent_name": wf_name or "Voice Agent",
                        "workflow_run_id": u.workflow_run_id,
                        "channel": u.channel,
                        "direction": u.direction,
                        "duration_seconds": u.duration_seconds,
                        "billed_minutes": u.billed_minutes,
                        "llm_provider": u.llm_provider,
                        "stt_provider": u.stt_provider,
                        "tts_provider": u.tts_provider,
                        "telephony_provider": u.telephony_provider,
                        "provider_cost_usd": millicents_to_usd(u.provider_cost_millicents),
                        "markup_usd": millicents_to_usd(u.markup_millicents),
                        "platform_fee_usd": millicents_to_usd(u.platform_fee_millicents),
                        "total_charge_usd": millicents_to_usd(u.total_charge_millicents),
                        "created_at": u.created_at.isoformat(),
                    }
                    for u, wf_name in usage_rows
                ],
                "invoices": [
                    {
                        "id": o.id,
                        "order_uuid": o.order_uuid,
                        "invoice_number": o.invoice_number,
                        "gateway": o.gateway,
                        "amount_usd": millicents_to_usd(o.amount_millicents),
                        "currency": o.currency,
                        "status": o.status,
                        "payment_method_summary": o.payment_method_summary,
                        "dispute_status": o.dispute_status,
                        "paid_at": o.paid_at.isoformat() if o.paid_at else None,
                        "created_at": o.created_at.isoformat(),
                    }
                    for o in order_rows
                ],
            }


@router.patch("/settings")
async def update_wallet_settings(
    payload: WalletSettingsPayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "billing"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            _, wallet = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )
            if payload.low_balance_threshold_usd is not None:
                wallet.low_balance_threshold_millicents = usd_to_millicents(
                    payload.low_balance_threshold_usd
                )
            if payload.auto_stop_on_zero is not None:
                wallet.auto_stop_on_zero = payload.auto_stop_on_zero
            wallet.updated_at = datetime.now(UTC)
            return {
                "ok": True,
                "low_balance_threshold_usd": millicents_to_usd(
                    wallet.low_balance_threshold_millicents
                ),
                "auto_stop_on_zero": wallet.auto_stop_on_zero,
            }


@router.post("/topup")
async def create_wallet_topup(
    request: Request,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "billing"]))],
) -> Dict[str, Any]:
    """Create a prepaid wallet top-up order via the configured payment-provider adapter."""
    enforce_rate_limit(
        request, scope="wallet_topup", limit=20, window_seconds=60, identifier=str(ctx.organization_id)
    )
    raw_json = await request.json()
    assert_no_raw_card_data(raw_json)

    amount_usd = float(raw_json.get("amount_usd") or 0)
    if amount_usd < 5.0 or amount_usd > 25_000.0:
        raise HTTPException(
            status_code=400, detail="Top-up amount must be between $5.00 and $25,000.00 USD."
        )

    gateway_id = raw_json.get("gateway")
    idempotency_token = str(raw_json.get("idempotency_key") or uuid.uuid4().hex)
    gateway = get_payment_gateway(gateway_id)
    amount_mc = usd_to_millicents(amount_usd)

    # Check if an order with this client idempotency key already exists for this org
    async with db_client.async_session() as session:
        async with session.begin():
            existing_ledger = await session.execute(
                select(VeltrixLedgerEntryModel).where(
                    VeltrixLedgerEntryModel.organization_id == ctx.organization_id,
                    VeltrixLedgerEntryModel.idempotency_key == f"topup:{ctx.organization_id}:{idempotency_token}",
                )
            )
            dup = existing_ledger.scalar_one_or_none()
            if dup is not None:
                _, w = await ensure_org_wallet_and_profile(session, organization_id=ctx.organization_id)
                return {
                    "ok": True,
                    "duplicate": True,
                    "status": "paid",
                    "balance_usd": millicents_to_usd(w.balance_millicents),
                }

    order_uuid = f"vx_ord_{uuid.uuid4().hex[:20]}"
    invoice_number = f"INV-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    return_url = f"{UI_APP_URL.rstrip('/')}/wallet"

    session_result = await gateway.create_topup_session(
        order_uuid=order_uuid,
        organization_id=ctx.organization_id,
        amount_usd=amount_usd,
        amount_millicents=amount_mc,
        currency="USD",
        customer_email=ctx.user.email,
        return_url=return_url,
    )

    async with db_client.async_session() as session:
        async with session.begin():
            order = VeltrixPaymentOrderModel(
                order_uuid=order_uuid,
                organization_id=ctx.organization_id,
                created_by_user_id=ctx.user.id,
                gateway=session_result.gateway,
                external_session_id=session_result.external_session_id,
                amount_millicents=amount_mc,
                currency="USD",
                status="paid" if session_result.instant_settled else "pending",
                invoice_number=invoice_number,
                payment_method_summary=session_result.payment_method_summary,
                metadata_json=session_result.raw_metadata,
                paid_at=datetime.now(UTC) if session_result.instant_settled else None,
            )
            session.add(order)
            await session.flush()

            balance_usd = 0.0
            if session_result.instant_settled:
                entry, wallet, _ = await apply_wallet_mutation_locked(
                    session,
                    organization_id=ctx.organization_id,
                    entry_type="topup",
                    delta_millicents=amount_mc,
                    idempotency_key=f"topup:{ctx.organization_id}:{idempotency_token}",
                    description=f"Wallet Top-Up ({invoice_number}) via {gateway.display_name}",
                    reference_type="payment_order",
                    reference_id=order_uuid,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    metadata_json={"invoice_number": invoice_number, "gateway": gateway.gateway_id},
                )
                order.ledger_entry_id = entry.id
                balance_usd = millicents_to_usd(wallet.balance_millicents)
            else:
                _, wallet = await ensure_org_wallet_and_profile(
                    session, organization_id=ctx.organization_id
                )
                balance_usd = millicents_to_usd(wallet.balance_millicents)

            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="billing.topup_initiated",
                    target_type="payment_order",
                    target_id=order_uuid,
                    details={
                        "amount_usd": amount_usd,
                        "gateway": gateway.gateway_id,
                        "status": order.status,
                        "invoice_number": invoice_number,
                    },
                )
            )

            return {
                "ok": True,
                "order_uuid": order_uuid,
                "invoice_number": invoice_number,
                "gateway": gateway.gateway_id,
                "status": order.status,
                "instant_settled": session_result.instant_settled,
                "checkout_url": session_result.checkout_url,
                "balance_usd": balance_usd,
            }


@router.post("/webhooks/{gateway_id}")
async def handle_payment_gateway_webhook(
    gateway_id: str,
    request: Request,
    x_veltrix_signature: Annotated[Optional[str], Header(alias="X-Veltrix-Signature")] = None,
    stripe_signature: Annotated[Optional[str], Header(alias="Stripe-Signature")] = None,
) -> Dict[str, Any]:
    """Authenticated HMAC-verified webhook handler for asynchronous payment settlement & disputes."""
    raw_body = await request.body()
    sig_header = x_veltrix_signature or stripe_signature or ""
    if gateway_id not in {"sandbox_instant", "stripe", "custom_hmac"}:
        raise HTTPException(status_code=404, detail="Unknown payment gateway")

    from api.veltrix.payments.adapter import GATEWAY_REGISTRY

    adapter = GATEWAY_REGISTRY[gateway_id]
    event = adapter.verify_and_parse_webhook(raw_body=raw_body, signature_header=sig_header)

    async with db_client.async_session() as session:
        async with session.begin():
            order_res = await session.execute(
                select(VeltrixPaymentOrderModel)
                .where(VeltrixPaymentOrderModel.order_uuid == event.order_uuid)
                .with_for_update()
            )
            order = order_res.scalar_one_or_none()
            if order is None:
                raise HTTPException(status_code=404, detail="Payment order not found")

            if event.event_type == "payment.succeeded":
                if order.status != "paid":
                    entry, _, _ = await apply_wallet_mutation_locked(
                        session,
                        organization_id=order.organization_id,
                        entry_type="topup",
                        delta_millicents=order.amount_millicents,
                        idempotency_key=f"webhook_topup:{order.order_uuid}",
                        description=f"Wallet Top-Up ({order.invoice_number}) settled via {gateway_id}",
                        reference_type="payment_order",
                        reference_id=order.order_uuid,
                        metadata_json={"invoice_number": order.invoice_number},
                    )
                    order.status = "paid"
                    order.paid_at = datetime.now(UTC)
                    order.ledger_entry_id = entry.id
                    order.payment_method_summary = event.payment_method_summary
            elif event.event_type == "payment.failed":
                if order.status == "pending":
                    order.status = "failed"
            elif event.event_type == "payment.disputed":
                order.status = "disputed"
                order.dispute_status = "open"
                await apply_wallet_mutation_locked(
                    session,
                    organization_id=order.organization_id,
                    entry_type="dispute_hold",
                    delta_millicents=-order.amount_millicents,
                    idempotency_key=f"dispute_hold:{order.order_uuid}",
                    description=f"Payment dispute hold for {order.invoice_number}",
                    reference_type="payment_order",
                    reference_id=order.order_uuid,
                    allow_negative_balance=True,
                )

    return {"received": True, "order_uuid": event.order_uuid, "event_type": event.event_type}


@router.get("/invoices/{order_uuid}")
async def get_invoice_detail(
    order_uuid: str,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    """Fetch org-scoped invoice details for viewing/printing."""
    async with db_client.async_session() as session:
        profile, _ = await ensure_org_wallet_and_profile(
            session, organization_id=ctx.organization_id
        )
        res = await session.execute(
            select(VeltrixPaymentOrderModel).where(
                VeltrixPaymentOrderModel.order_uuid == order_uuid,
                VeltrixPaymentOrderModel.organization_id == ctx.organization_id,
            )
        )
        order = res.scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=404, detail="Invoice not found.")
        return {
            "invoice_number": order.invoice_number,
            "order_uuid": order.order_uuid,
            "workspace_name": profile.name,
            "country": profile.country,
            "gateway": order.gateway,
            "amount_usd": millicents_to_usd(order.amount_millicents),
            "currency": order.currency,
            "status": order.status,
            "payment_method_summary": order.payment_method_summary,
            "paid_at": order.paid_at.isoformat() if order.paid_at else None,
            "created_at": order.created_at.isoformat(),
            "issuer": {
                "name": "VELTRIX AI Inc.",
                "product": "VELTRIX Voice AI Automation Platform",
                "billing_email": "billing@veltrix.ai",
            },
        }


@router.get("/usage-report.csv")
async def download_usage_report_csv(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
):
    """Downloadable itemized usage & billing CSV report for the authenticated workspace."""
    async with db_client.async_session() as session:
        res = await session.execute(
            select(VeltrixUsageRecordModel, WorkflowModel.name)
            .outerjoin(WorkflowModel, WorkflowModel.id == VeltrixUsageRecordModel.workflow_id)
            .where(VeltrixUsageRecordModel.organization_id == ctx.organization_id)
            .order_by(desc(VeltrixUsageRecordModel.created_at))
            .limit(5000)
        )
        rows = res.all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "usage_id",
            "timestamp_utc",
            "agent_name",
            "workflow_run_id",
            "channel",
            "direction",
            "duration_seconds",
            "billed_minutes",
            "llm_provider",
            "stt_provider",
            "tts_provider",
            "telephony_provider",
            "provider_cost_usd",
            "markup_usd",
            "platform_fee_usd",
            "total_charge_usd",
        ]
    )
    for u, wf_name in rows:
        writer.writerow(
            [
                u.id,
                u.created_at.isoformat(),
                wf_name or "Voice Agent",
                u.workflow_run_id or "",
                u.channel,
                u.direction,
                f"{u.duration_seconds:.2f}",
                f"{u.billed_minutes:.4f}",
                u.llm_provider,
                u.stt_provider,
                u.tts_provider,
                u.telephony_provider or "",
                f"{millicents_to_usd(u.provider_cost_millicents):.5f}",
                f"{millicents_to_usd(u.markup_millicents):.5f}",
                f"{millicents_to_usd(u.platform_fee_millicents):.5f}",
                f"{millicents_to_usd(u.total_charge_millicents):.5f}",
            ]
        )

    csv_bytes = buf.getvalue().encode("utf-8")
    filename = f"veltrix-usage-org-{ctx.organization_id}-{datetime.now(UTC).strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
