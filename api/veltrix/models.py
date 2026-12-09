"""VELTRIX AI SQLAlchemy ORM models.

Registered onto Dograh's shared ``Base`` metadata so Alembic and PostgreSQL
enforce foreign-key referential integrity with ``users``, ``organizations``,
``workflows``, and ``workflow_runs`` while keeping all VELTRIX SaaS schema
isolated in ``veltrix_*`` tables.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from api.db.models import Base


class VeltrixWorkspaceProfileModel(Base):
    """Multi-tenant workspace profile, status, privacy retention, and onboarding metadata."""

    __tablename__ = "veltrix_workspace_profiles"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    name = Column(String(160), nullable=False)
    slug = Column(String(160), nullable=False, unique=True, index=True)
    business_type = Column(String(64), nullable=False, default="general")
    country = Column(String(8), nullable=False, default="US")
    timezone = Column(String(64), nullable=False, default="UTC")
    default_language = Column(String(16), nullable=False, default="en-US")
    status = Column(
        String(32), nullable=False, default="active"
    )  # active | suspended
    suspension_reason = Column(Text, nullable=True)
    recording_enabled = Column(Boolean, nullable=False, default=True)
    pii_redaction_enabled = Column(Boolean, nullable=False, default=False)
    retention_days = Column(Integer, nullable=False, default=90)
    onboarding_step = Column(Integer, nullable=False, default=1)
    onboarding_completed = Column(Boolean, nullable=False, default=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class VeltrixWorkspaceMemberModel(Base):
    """Role-based access control (RBAC) membership per workspace."""

    __tablename__ = "veltrix_workspace_members"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    display_name = Column(String(160), nullable=True)
    role = Column(
        String(32), nullable=False, default="owner"
    )  # owner | admin | operator | billing | viewer
    status = Column(String(32), nullable=False, default="active")
    invited_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "user_id", name="uq_veltrix_workspace_member"
        ),
    )


class VeltrixPasswordResetTokenModel(Base):
    """Single-use hashed password reset tokens."""

    __tablename__ = "veltrix_password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash = Column(String(128), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    request_ip = Column(String(64), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VeltrixWalletModel(Base):
    """Prepaid customer wallet per organization.

    Amounts are stored in minor units (1/10,000 USD = 0.01 cents = ``micro_cents``
    or integer ``millicents``: here ``balance_millicents`` where 100,000 = $1.00 USD,
    i.e., $0.00001 precision) so per-second voice and LLM/STT/TTS metering never
    suffers floating-point drift.
    """

    __tablename__ = "veltrix_wallets"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    currency = Column(String(8), nullable=False, default="USD")
    balance_millicents = Column(BigInteger, nullable=False, default=0)
    low_balance_threshold_millicents = Column(
        BigInteger, nullable=False, default=500_000
    )  # $5.00 default
    auto_stop_on_zero = Column(Boolean, nullable=False, default=True)
    low_balance_alert_active = Column(Boolean, nullable=False, default=False)
    last_low_balance_alert_at = Column(DateTime(timezone=True), nullable=True)
    total_topped_up_millicents = Column(BigInteger, nullable=False, default=0)
    total_debited_millicents = Column(BigInteger, nullable=False, default=0)
    total_refunded_millicents = Column(BigInteger, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        CheckConstraint(
            "low_balance_threshold_millicents >= 0",
            name="ck_veltrix_wallet_low_threshold_nonneg",
        ),
    )


class VeltrixLedgerEntryModel(Base):
    """Append-only, immutable financial ledger for wallet credits, call charges, refunds, and adjustments.

    ``idempotency_key`` is globally unique so duplicate webhook deliveries,
    post-call retries, or concurrent requests never double-charge or double-credit.
    """

    __tablename__ = "veltrix_ledger_entries"

    id = Column(Integer, primary_key=True, index=True)
    wallet_id = Column(
        Integer,
        ForeignKey("veltrix_wallets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    entry_type = Column(
        String(32), nullable=False, index=True
    )  # topup | starter_credit | usage_debit | refund | admin_adjustment | dispute_hold | dispute_release
    delta_millicents = Column(BigInteger, nullable=False)
    balance_before_millicents = Column(BigInteger, nullable=False)
    balance_after_millicents = Column(BigInteger, nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    idempotency_key = Column(String(160), nullable=False, unique=True, index=True)
    reference_type = Column(String(48), nullable=True)
    reference_id = Column(String(128), nullable=True)
    description = Column(Text, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class VeltrixUsageRecordModel(Base):
    """Immutable per-call metered usage & cost breakdown record."""

    __tablename__ = "veltrix_usage_records"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    workflow_id = Column(Integer, ForeignKey("workflows.id"), nullable=True, index=True)
    workflow_run_id = Column(
        Integer,
        ForeignKey("workflow_runs.id"),
        nullable=True,
        unique=True,
        index=True,
    )
    ledger_entry_id = Column(
        Integer, ForeignKey("veltrix_ledger_entries.id"), nullable=True
    )
    channel = Column(String(32), nullable=False, default="web")  # web | telephony | livekit
    direction = Column(String(16), nullable=False, default="inbound")
    duration_seconds = Column(Float, nullable=False, default=0.0)
    billed_minutes = Column(Float, nullable=False, default=0.0)
    llm_provider = Column(String(64), nullable=False, default="openai")
    stt_provider = Column(String(64), nullable=False, default="deepgram")
    tts_provider = Column(String(64), nullable=False, default="elevenlabs")
    telephony_provider = Column(String(64), nullable=True)
    provider_cost_millicents = Column(BigInteger, nullable=False, default=0)
    platform_fee_millicents = Column(BigInteger, nullable=False, default=0)
    markup_millicents = Column(BigInteger, nullable=False, default=0)
    total_charge_millicents = Column(BigInteger, nullable=False, default=0)
    pricing_snapshot = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VeltrixPaymentOrderModel(Base):
    """Gateway-agnostic payment checkout / top-up order. Never stores raw card PAN/CVV."""

    __tablename__ = "veltrix_payment_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_uuid = Column(String(64), nullable=False, unique=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    gateway = Column(
        String(48), nullable=False
    )  # sandbox_instant | stripe | checkout_hmac
    external_session_id = Column(String(160), nullable=True, index=True)
    amount_millicents = Column(BigInteger, nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    status = Column(
        String(32), nullable=False, default="pending", index=True
    )  # pending | paid | failed | refunded | disputed
    invoice_number = Column(String(64), nullable=False, unique=True, index=True)
    payment_method_summary = Column(
        String(64), nullable=True
    )  # e.g. "card_brand=visa,last4=4242" (tokenized summary only, never raw card)
    ledger_entry_id = Column(
        Integer, ForeignKey("veltrix_ledger_entries.id"), nullable=True
    )
    dispute_status = Column(String(32), nullable=True)  # open | won | lost | refunded
    dispute_notes = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=False, default=dict)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VeltrixPricingConfigModel(Base):
    """Platform-wide configurable provider base costs, per-minute platform fee, and markup rules."""

    __tablename__ = "veltrix_pricing_configs"

    id = Column(Integer, primary_key=True, index=True)
    config_key = Column(String(64), nullable=False, unique=True, default="default")
    currency = Column(String(8), nullable=False, default="USD")
    platform_fee_per_min_millicents = Column(
        BigInteger, nullable=False, default=2_500
    )  # $0.025 / min
    markup_percent = Column(Float, nullable=False, default=35.0)  # 35% markup on provider cost
    minimum_call_seconds = Column(Integer, nullable=False, default=15)
    billing_increment_seconds = Column(Integer, nullable=False, default=6)
    starter_credit_millicents = Column(
        BigInteger, nullable=False, default=500_000
    )  # $5.00 welcome test credit (configurable to 0)
    minimum_balance_to_start_millicents = Column(
        BigInteger, nullable=False, default=15_000
    )  # $0.15 min balance required to start a paid call
    provider_rates_per_min_millicents = Column(
        JSONB, nullable=False, default=dict
    )  # e.g. {"llm:openai": 3000, "stt:deepgram": 1200, "tts:elevenlabs": 3600, "telephony:twilio": 1400, ...}
    provider_catalog = Column(JSONB, nullable=False, default=dict)
    updated_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class VeltrixContactModel(Base):
    """Multi-tenant Contact & Lead CRM scoped strictly by organization_id."""

    __tablename__ = "veltrix_contacts"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    full_name = Column(String(160), nullable=False)
    phone_number = Column(String(48), nullable=False, index=True)
    email = Column(String(160), nullable=True)
    company = Column(String(160), nullable=True)
    lead_status = Column(
        String(32), nullable=False, default="new", index=True
    )  # new | contacted | qualified | booked | follow_up | closed_won | do_not_call
    source = Column(String(64), nullable=False, default="manual")
    tags = Column(JSONB, nullable=False, default=list)
    notes = Column(Text, nullable=True)
    assigned_workflow_id = Column(
        Integer, ForeignKey("workflows.id", ondelete="SET NULL"), nullable=True
    )
    last_call_run_id = Column(
        Integer, ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True
    )
    last_contacted_at = Column(DateTime(timezone=True), nullable=True)
    custom_fields = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        Index("ix_veltrix_contacts_org_phone", "organization_id", "phone_number"),
    )


class VeltrixAuditLogModel(Base):
    """Immutable security & administrative audit trail."""

    __tablename__ = "veltrix_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email = Column(String(160), nullable=True)
    action = Column(String(96), nullable=False, index=True)
    target_type = Column(String(64), nullable=False)
    target_id = Column(String(128), nullable=True)
    ip_address = Column(String(64), nullable=True)
    details = Column(JSONB, nullable=False, default=dict)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class VeltrixNotificationModel(Base):
    """Workspace in-app notifications (low balance alerts, suspension notices, setup milestones)."""

    __tablename__ = "veltrix_notifications"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    severity = Column(String(24), nullable=False, default="info")  # info | warning | critical
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False)
    action_url = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
