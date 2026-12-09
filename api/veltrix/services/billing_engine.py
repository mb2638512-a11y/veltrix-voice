"""VELTRIX AI Wallet, Metered Usage, and Pay-As-You-Go Billing Engine.

Key guarantees:
1. Row-level locking (`SELECT ... FOR UPDATE`) on `veltrix_wallets` prevents
   race conditions under concurrent call completions, top-ups, and refunds.
2. Globally unique `idempotency_key` on `veltrix_ledger_entries` + unique
   `workflow_run_id` on `veltrix_usage_records` prevents duplicate deductions.
3. Append-only immutable financial ledger (backed by PostgreSQL trigger
   `trg_veltrix_ledger_immutable` blocking UPDATE and DELETE).
4. Transparent cost calculation:
   - Actual provider cost (LLM + STT + TTS + Telephony per-minute base rates)
   - Configurable VELTRIX markup % + per-minute platform fee
   - Billed duration rounded to configurable increment (e.g., 6-second increments)
5. Automatic low-balance notification generation and zero-balance paid call gate.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.db import db_client
from api.veltrix.models import (
    VeltrixAuditLogModel,
    VeltrixLedgerEntryModel,
    VeltrixNotificationModel,
    VeltrixPaymentOrderModel,
    VeltrixPricingConfigModel,
    VeltrixUsageRecordModel,
    VeltrixWalletModel,
    VeltrixWorkspaceProfileModel,
)

MILLICENTS_PER_USD = 100_000  # 100,000 millicents = $1.00000 USD

DEFAULT_PROVIDER_RATES_PER_MIN_MILLICENTS: Dict[str, int] = {
    # LLM base cost per voice minute ($0.015 - $0.045 / min)
    "llm:openai": 2_800,
    "llm:anthropic": 3_400,
    "llm:groq": 900,
    "llm:google": 1_600,
    "llm:openrouter": 2_500,
    "llm:azure": 2_800,
    "llm:veltrix_sim": 0,
    # STT base cost per voice minute ($0.008 - $0.018 / min)
    "stt:deepgram": 1_100,
    "stt:speechmatics": 1_500,
    "stt:openai": 1_200,
    "stt:sarvam": 1_000,
    "stt:azure": 1_400,
    "stt:veltrix_sim": 0,
    # TTS base cost per voice minute ($0.015 - $0.045 / min)
    "tts:elevenlabs": 3_600,
    "tts:cartesia": 2_400,
    "tts:deepgram": 1_500,
    "tts:openai": 1_800,
    "tts:sarvam": 1_400,
    "tts:veltrix_sim": 0,
    # Telephony / WebRTC transport per minute
    "telephony:twilio": 1_400,
    "telephony:telnyx": 900,
    "telephony:vonage": 1_300,
    "telephony:plivo": 1_100,
    "telephony:vobiz": 1_000,
    "telephony:exotel": 1_200,
    "telephony:cloudonix": 1_000,
    "telephony:ari": 500,
    "telephony:livekit": 600,
    "telephony:web": 400,
}

DEFAULT_PROVIDER_CATALOG: Dict[str, Any] = {
    "llm": [
        {"id": "openai", "name": "OpenAI (GPT-4.1 / Realtime)", "enabled": True},
        {"id": "anthropic", "name": "Anthropic Claude", "enabled": True},
        {"id": "groq", "name": "Groq LPU Ultra-Low Latency", "enabled": True},
        {"id": "google", "name": "Google Gemini", "enabled": True},
        {"id": "openrouter", "name": "OpenRouter", "enabled": True},
    ],
    "stt": [
        {"id": "deepgram", "name": "Deepgram Nova-3", "enabled": True},
        {"id": "speechmatics", "name": "Speechmatics Realtime", "enabled": True},
        {"id": "openai", "name": "OpenAI Whisper / GPT-4o Transcribe", "enabled": True},
        {"id": "sarvam", "name": "Sarvam AI Multilingual", "enabled": True},
    ],
    "tts": [
        {"id": "elevenlabs", "name": "ElevenLabs Flash v2.5", "enabled": True},
        {"id": "cartesia", "name": "Cartesia Sonic", "enabled": True},
        {"id": "deepgram", "name": "Deepgram Aura", "enabled": True},
        {"id": "openai", "name": "OpenAI Audio TTS", "enabled": True},
    ],
    "telephony": [
        {"id": "twilio", "name": "Twilio Programmable Voice & Elastic SIP", "enabled": True},
        {"id": "telnyx", "name": "Telnyx Voice API", "enabled": True},
        {"id": "vonage", "name": "Vonage Voice API", "enabled": True},
        {"id": "plivo", "name": "Plivo Voice", "enabled": True},
        {"id": "ari", "name": "Asterisk ARI / Custom SIP PBX", "enabled": True},
        {"id": "livekit", "name": "LiveKit WebRTC & SIP Bridge", "enabled": True},
    ],
}


def usd_to_millicents(amount_usd: float) -> int:
    return int(round(float(amount_usd) * MILLICENTS_PER_USD))


def millicents_to_usd(millicents: int) -> float:
    return round(int(millicents) / MILLICENTS_PER_USD, 5)


@dataclass
class RateEstimate:
    billed_seconds: float
    billed_minutes: float
    provider_cost_millicents: int
    markup_millicents: int
    platform_fee_millicents: int
    total_charge_millicents: int
    effective_per_min_usd: float
    breakdown: Dict[str, Any]


def calculate_call_pricing(
    *,
    duration_seconds: float,
    pricing: VeltrixPricingConfigModel,
    llm_provider: str = "openai",
    stt_provider: str = "deepgram",
    tts_provider: str = "elevenlabs",
    telephony_provider: str = "web",
) -> RateEstimate:
    """Deterministic metered call cost calculator."""
    if duration_seconds <= 0:
        return RateEstimate(
            billed_seconds=0.0,
            billed_minutes=0.0,
            provider_cost_millicents=0,
            markup_millicents=0,
            platform_fee_millicents=0,
            total_charge_millicents=0,
            effective_per_min_usd=0.0,
            breakdown={},
        )

    min_sec = max(1, int(pricing.minimum_call_seconds or 15))
    inc_sec = max(1, int(pricing.billing_increment_seconds or 6))
    effective_sec = max(float(min_sec), float(duration_seconds))
    billed_seconds = float(math.ceil(effective_sec / inc_sec) * inc_sec)
    billed_minutes = billed_seconds / 60.0

    rates = {
        **DEFAULT_PROVIDER_RATES_PER_MIN_MILLICENTS,
        **(pricing.provider_rates_per_min_millicents or {}),
    }

    llm_rate = int(rates.get(f"llm:{llm_provider}", rates["llm:openai"]))
    stt_rate = int(rates.get(f"stt:{stt_provider}", rates["stt:deepgram"]))
    tts_rate = int(rates.get(f"tts:{tts_provider}", rates["tts:elevenlabs"]))
    tel_rate = int(rates.get(f"telephony:{telephony_provider}", rates["telephony:web"]))

    base_per_min = llm_rate + stt_rate + tts_rate + tel_rate
    provider_cost = int(round(base_per_min * billed_minutes))
    markup_pct = max(0.0, float(pricing.markup_percent or 0.0))
    markup = int(round(provider_cost * (markup_pct / 100.0)))
    platform_fee = int(round(int(pricing.platform_fee_per_min_millicents or 0) * billed_minutes))
    total_charge = provider_cost + markup + platform_fee

    per_min_total_mc = base_per_min + round(base_per_min * (markup_pct / 100.0)) + int(
        pricing.platform_fee_per_min_millicents or 0
    )

    return RateEstimate(
        billed_seconds=billed_seconds,
        billed_minutes=round(billed_minutes, 4),
        provider_cost_millicents=provider_cost,
        markup_millicents=markup,
        platform_fee_millicents=platform_fee,
        total_charge_millicents=total_charge,
        effective_per_min_usd=millicents_to_usd(per_min_total_mc),
        breakdown={
            "llm_provider": llm_provider,
            "llm_per_min_usd": millicents_to_usd(llm_rate),
            "stt_provider": stt_provider,
            "stt_per_min_usd": millicents_to_usd(stt_rate),
            "tts_provider": tts_provider,
            "tts_per_min_usd": millicents_to_usd(tts_rate),
            "telephony_provider": telephony_provider,
            "telephony_per_min_usd": millicents_to_usd(tel_rate),
            "platform_fee_per_min_usd": millicents_to_usd(
                int(pricing.platform_fee_per_min_millicents or 0)
            ),
            "markup_percent": markup_pct,
            "minimum_call_seconds": min_sec,
            "billing_increment_seconds": inc_sec,
        },
    )


async def ensure_pricing_config(session: AsyncSession) -> VeltrixPricingConfigModel:
    res = await session.execute(
        select(VeltrixPricingConfigModel).where(
            VeltrixPricingConfigModel.config_key == "default"
        )
    )
    cfg = res.scalar_one_or_none()
    if cfg is None:
        cfg = VeltrixPricingConfigModel(
            config_key="default",
            currency="USD",
            platform_fee_per_min_millicents=2_500,
            markup_percent=35.0,
            minimum_call_seconds=15,
            billing_increment_seconds=6,
            starter_credit_millicents=500_000,  # $5.00 starter evaluation credit
            minimum_balance_to_start_millicents=15_000,  # $0.15 minimum
            provider_rates_per_min_millicents=DEFAULT_PROVIDER_RATES_PER_MIN_MILLICENTS,
            provider_catalog=DEFAULT_PROVIDER_CATALOG,
        )
        session.add(cfg)
        await session.flush()
    return cfg


async def ensure_org_wallet_and_profile(
    session: AsyncSession,
    *,
    organization_id: int,
    workspace_name: Optional[str] = None,
    owner_user_id: Optional[int] = None,
    grant_starter_credit: bool = True,
) -> tuple[VeltrixWorkspaceProfileModel, VeltrixWalletModel]:
    """Idempotently ensure workspace profile and prepaid wallet exist for an organization."""
    pricing = await ensure_pricing_config(session)

    prof_res = await session.execute(
        select(VeltrixWorkspaceProfileModel).where(
            VeltrixWorkspaceProfileModel.organization_id == organization_id
        )
    )
    profile = prof_res.scalar_one_or_none()
    if profile is None:
        default_name = (workspace_name or f"Workspace {organization_id}").strip()
        slug = f"ws-{organization_id}-{default_name.lower()[:24].replace(' ', '-')}"
        slug = "".join(c if c.isalnum() or c == "-" else "-" for c in slug).strip("-")
        profile = VeltrixWorkspaceProfileModel(
            organization_id=organization_id,
            name=default_name,
            slug=slug,
        )
        session.add(profile)
        await session.flush()

    wallet_res = await session.execute(
        select(VeltrixWalletModel).where(
            VeltrixWalletModel.organization_id == organization_id
        )
    )
    wallet = wallet_res.scalar_one_or_none()
    if wallet is None:
        wallet = VeltrixWalletModel(
            organization_id=organization_id,
            currency=pricing.currency,
            balance_millicents=0,
            low_balance_threshold_millicents=500_000,
            auto_stop_on_zero=True,
        )
        session.add(wallet)
        await session.flush()

        if grant_starter_credit and int(pricing.starter_credit_millicents or 0) > 0:
            starter = int(pricing.starter_credit_millicents)
            wallet.balance_millicents = starter
            wallet.total_topped_up_millicents = starter
            entry = VeltrixLedgerEntryModel(
                wallet_id=wallet.id,
                organization_id=organization_id,
                entry_type="starter_credit",
                delta_millicents=starter,
                balance_before_millicents=0,
                balance_after_millicents=starter,
                currency=pricing.currency,
                idempotency_key=f"starter_credit:org:{organization_id}",
                reference_type="onboarding",
                reference_id=str(organization_id),
                description=f"VELTRIX AI Welcome Voice Credit (${millicents_to_usd(starter):.2f})",
                actor_user_id=owner_user_id,
                metadata_json={"auto_granted": True},
            )
            session.add(entry)
            await session.flush()

    return profile, wallet


async def check_can_start_paid_call(
    organization_id: int, *, is_browser_sandbox_preview: bool = False
) -> tuple[bool, str, float]:
    """Enforce workspace suspension and prepaid wallet balance before starting paid calls."""
    async with db_client.async_session() as session:
        async with session.begin():
            pricing = await ensure_pricing_config(session)
            profile, wallet = await ensure_org_wallet_and_profile(
                session, organization_id=organization_id
            )
            if profile.status == "suspended":
                reason = profile.suspension_reason or "Workspace suspended by platform administrator."
                return False, f"Workspace suspended: {reason}", millicents_to_usd(wallet.balance_millicents)

            if is_browser_sandbox_preview:
                return True, "ok", millicents_to_usd(wallet.balance_millicents)

            min_required = int(pricing.minimum_balance_to_start_millicents or 15_000)
            if wallet.auto_stop_on_zero and wallet.balance_millicents < min_required:
                return (
                    False,
                    f"Insufficient wallet balance (${millicents_to_usd(wallet.balance_millicents):.2f}). "
                    f"Minimum ${millicents_to_usd(min_required):.2f} required to start paid calls. Please top up your wallet.",
                    millicents_to_usd(wallet.balance_millicents),
                )
            return True, "ok", millicents_to_usd(wallet.balance_millicents)


async def apply_wallet_mutation_locked(
    session: AsyncSession,
    *,
    organization_id: int,
    entry_type: str,
    delta_millicents: int,
    idempotency_key: str,
    description: str,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
    allow_negative_balance: bool = False,
) -> tuple[VeltrixLedgerEntryModel, VeltrixWalletModel, bool]:
    """Atomically mutate wallet balance with row-level `SELECT ... FOR UPDATE` and idempotency."""
    # 1. Fast idempotency check
    existing_res = await session.execute(
        select(VeltrixLedgerEntryModel).where(
            VeltrixLedgerEntryModel.idempotency_key == idempotency_key
        )
    )
    existing = existing_res.scalar_one_or_none()
    if existing is not None:
        wallet_res = await session.execute(
            select(VeltrixWalletModel).where(VeltrixWalletModel.id == existing.wallet_id)
        )
        return existing, wallet_res.scalar_one(), False

    # 2. Ensure wallet exists, then acquire row-level lock
    await ensure_org_wallet_and_profile(session, organization_id=organization_id)
    locked_res = await session.execute(
        select(VeltrixWalletModel)
        .where(VeltrixWalletModel.organization_id == organization_id)
        .with_for_update()
    )
    wallet = locked_res.scalar_one()

    # Re-check idempotency after acquiring wallet lock to defeat concurrent racers
    existing_res2 = await session.execute(
        select(VeltrixLedgerEntryModel).where(
            VeltrixLedgerEntryModel.idempotency_key == idempotency_key
        )
    )
    existing2 = existing_res2.scalar_one_or_none()
    if existing2 is not None:
        return existing2, wallet, False

    before = int(wallet.balance_millicents)
    after = before + int(delta_millicents)
    if after < 0 and not allow_negative_balance:
        raise HTTPException(
            status_code=402,
            detail=(
                f"Insufficient wallet funds: balance ${millicents_to_usd(before):.2f} "
                f"cannot cover ${millicents_to_usd(abs(delta_millicents)):.2f}."
            ),
        )

    wallet.balance_millicents = after
    wallet.updated_at = datetime.now(UTC)
    if delta_millicents > 0:
        if entry_type == "refund":
            wallet.total_refunded_millicents = int(wallet.total_refunded_millicents) + delta_millicents
        else:
            wallet.total_topped_up_millicents = int(wallet.total_topped_up_millicents) + delta_millicents
    elif delta_millicents < 0:
        wallet.total_debited_millicents = int(wallet.total_debited_millicents) + abs(delta_millicents)

    # Low-balance notification state machine
    if after <= int(wallet.low_balance_threshold_millicents):
        if not wallet.low_balance_alert_active:
            wallet.low_balance_alert_active = True
            wallet.last_low_balance_alert_at = datetime.now(UTC)
            severity = "critical" if after <= 0 else "warning"
            title = (
                "Wallet Balance Exhausted — Paid Calls Paused"
                if after <= 0
                else "Low Wallet Balance Alert"
            )
            msg = (
                f"Your VELTRIX prepaid balance is ${millicents_to_usd(after):.2f} "
                f"(threshold: ${millicents_to_usd(wallet.low_balance_threshold_millicents):.2f}). "
                "Add funds to prevent interruption to inbound and outbound calls."
            )
            session.add(
                VeltrixNotificationModel(
                    organization_id=organization_id,
                    severity=severity,
                    title=title,
                    message=msg,
                    action_url="/wallet",
                )
            )
    else:
        wallet.low_balance_alert_active = False

    entry = VeltrixLedgerEntryModel(
        wallet_id=wallet.id,
        organization_id=organization_id,
        entry_type=entry_type,
        delta_millicents=delta_millicents,
        balance_before_millicents=before,
        balance_after_millicents=after,
        currency=wallet.currency,
        idempotency_key=idempotency_key,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        actor_user_id=actor_user_id,
        metadata_json=metadata_json or {},
    )
    session.add(entry)
    await session.flush()

    if entry_type in {"refund", "admin_adjustment", "dispute_hold", "dispute_release"}:
        session.add(
            VeltrixAuditLogModel(
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                action=f"wallet.{entry_type}",
                target_type="wallet",
                target_id=str(wallet.id),
                details={
                    "delta_usd": millicents_to_usd(delta_millicents),
                    "balance_after_usd": millicents_to_usd(after),
                    "description": description,
                    "idempotency_key": idempotency_key,
                },
            )
        )
        await session.flush()

    return entry, wallet, True


async def meter_and_charge_call(
    *,
    organization_id: int,
    workflow_id: Optional[int],
    workflow_run_id: int,
    duration_seconds: float,
    channel: str = "web",
    direction: str = "inbound",
    llm_provider: str = "openai",
    stt_provider: str = "deepgram",
    tts_provider: str = "elevenlabs",
    telephony_provider: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Idempotently record usage for a completed call and deduct from organization wallet."""
    if duration_seconds <= 0:
        return None

    async with db_client.async_session() as session:
        async with session.begin():
            # Acquire row lock on organization wallet FIRST so concurrent completion webhooks
            # for the same workflow_run_id serialize cleanly without duplicate inserts or IntegrityErrors.
            await ensure_org_wallet_and_profile(session, organization_id=organization_id)
            await session.execute(
                select(VeltrixWalletModel)
                .where(VeltrixWalletModel.organization_id == organization_id)
                .with_for_update()
            )

            existing_res = await session.execute(
                select(VeltrixUsageRecordModel).where(
                    VeltrixUsageRecordModel.workflow_run_id == workflow_run_id
                )
            )
            existing = existing_res.scalar_one_or_none()
            if existing is not None:
                return {
                    "id": existing.id,
                    "duration_seconds": float(existing.duration_seconds),
                    "billed_minutes": float(existing.billed_minutes),
                    "total_charge_millicents": int(existing.total_charge_millicents),
                    "total_charge_usd": millicents_to_usd(existing.total_charge_millicents),
                }

            pricing = await ensure_pricing_config(session)
            tel_key = telephony_provider or ("web" if channel == "web" else "twilio")
            estimate = calculate_call_pricing(
                duration_seconds=duration_seconds,
                pricing=pricing,
                llm_provider=llm_provider,
                stt_provider=stt_provider,
                tts_provider=tts_provider,
                telephony_provider=tel_key,
            )

            ledger_entry_id = None
            if estimate.total_charge_millicents > 0:
                entry, _, _ = await apply_wallet_mutation_locked(
                    session,
                    organization_id=organization_id,
                    entry_type="usage_debit",
                    delta_millicents=-estimate.total_charge_millicents,
                    idempotency_key=f"usage_debit:run:{workflow_run_id}",
                    description=(
                        f"Voice AI Call #{workflow_run_id} ({estimate.billed_seconds:.0f}s "
                        f"via {tel_key})"
                    ),
                    reference_type="workflow_run",
                    reference_id=str(workflow_run_id),
                    metadata_json=estimate.breakdown,
                    # Post-call settlement allows negative floor if an active call ran slightly past remaining balance
                    allow_negative_balance=True,
                )
                ledger_entry_id = entry.id

            usage = VeltrixUsageRecordModel(
                organization_id=organization_id,
                workflow_id=workflow_id,
                workflow_run_id=workflow_run_id,
                ledger_entry_id=ledger_entry_id,
                channel=channel,
                direction=direction,
                duration_seconds=round(float(duration_seconds), 2),
                billed_minutes=estimate.billed_minutes,
                llm_provider=llm_provider,
                stt_provider=stt_provider,
                tts_provider=tts_provider,
                telephony_provider=tel_key,
                provider_cost_millicents=estimate.provider_cost_millicents,
                platform_fee_millicents=estimate.platform_fee_millicents,
                markup_millicents=estimate.markup_millicents,
                total_charge_millicents=estimate.total_charge_millicents,
                pricing_snapshot=estimate.breakdown,
            )
            session.add(usage)
            await session.flush()
            return {
                "id": usage.id,
                "duration_seconds": float(usage.duration_seconds),
                "billed_minutes": float(usage.billed_minutes),
                "total_charge_millicents": int(usage.total_charge_millicents),
                "total_charge_usd": millicents_to_usd(usage.total_charge_millicents),
            }
