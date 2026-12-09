"""Add VELTRIX AI multi-tenant SaaS tables (workspaces, RBAC, wallet, ledger, usage, payments, CRM, audit logs).

Revision ID: veltrix_0001_saas
Revises: eac3f1de7658
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "veltrix_0001_saas"
down_revision = "eac3f1de7658"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE storage_backend ADD VALUE IF NOT EXISTS 'local'")
    op.execute("ALTER TYPE recording_storage_backend ADD VALUE IF NOT EXISTS 'local'")
    op.create_table(
        "veltrix_workspace_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False, unique=True),
        sa.Column(
            "business_type",
            sa.String(length=64),
            nullable=False,
            server_default="general",
        ),
        sa.Column(
            "country", sa.String(length=8), nullable=False, server_default="US"
        ),
        sa.Column(
            "timezone", sa.String(length=64), nullable=False, server_default="UTC"
        ),
        sa.Column(
            "default_language",
            sa.String(length=16),
            nullable=False,
            server_default="en-US",
        ),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="active"
        ),
        sa.Column("suspension_reason", sa.Text(), nullable=True),
        sa.Column(
            "recording_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "pii_redaction_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "retention_days", sa.Integer(), nullable=False, server_default="90"
        ),
        sa.Column(
            "onboarding_step", sa.Integer(), nullable=False, server_default="1"
        ),
        sa.Column(
            "onboarding_completed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_workspace_profiles_org_id",
        "veltrix_workspace_profiles",
        ["organization_id"],
        unique=True,
    )

    op.create_table(
        "veltrix_workspace_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("display_name", sa.String(length=160), nullable=True),
        sa.Column(
            "role", sa.String(length=32), nullable=False, server_default="owner"
        ),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="active"
        ),
        sa.Column(
            "invited_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "organization_id", "user_id", name="uq_veltrix_workspace_member"
        ),
    )
    op.create_index(
        "ix_veltrix_workspace_members_org_id",
        "veltrix_workspace_members",
        ["organization_id"],
    )
    op.create_index(
        "ix_veltrix_workspace_members_user_id",
        "veltrix_workspace_members",
        ["user_id"],
    )

    op.create_table(
        "veltrix_password_reset_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "token_hash", sa.String(length=128), nullable=False, unique=True
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_ip", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_password_reset_tokens_user",
        "veltrix_password_reset_tokens",
        ["user_id"],
    )

    op.create_table(
        "veltrix_wallets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "currency", sa.String(length=8), nullable=False, server_default="USD"
        ),
        sa.Column(
            "balance_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "low_balance_threshold_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="500000",
        ),
        sa.Column(
            "auto_stop_on_zero",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "low_balance_alert_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "last_low_balance_alert_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "total_topped_up_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "total_debited_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "total_refunded_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "low_balance_threshold_millicents >= 0",
            name="ck_veltrix_wallet_low_threshold_nonneg",
        ),
    )
    op.create_index(
        "ix_veltrix_wallets_org_id",
        "veltrix_wallets",
        ["organization_id"],
        unique=True,
    )

    op.create_table(
        "veltrix_ledger_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "wallet_id",
            sa.Integer(),
            sa.ForeignKey("veltrix_wallets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("entry_type", sa.String(length=32), nullable=False),
        sa.Column("delta_millicents", sa.BigInteger(), nullable=False),
        sa.Column("balance_before_millicents", sa.BigInteger(), nullable=False),
        sa.Column("balance_after_millicents", sa.BigInteger(), nullable=False),
        sa.Column(
            "currency", sa.String(length=8), nullable=False, server_default="USD"
        ),
        sa.Column(
            "idempotency_key", sa.String(length=160), nullable=False, unique=True
        ),
        sa.Column("reference_type", sa.String(length=48), nullable=True),
        sa.Column("reference_id", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_ledger_entries_org_id",
        "veltrix_ledger_entries",
        ["organization_id"],
    )
    op.create_index(
        "ix_veltrix_ledger_entries_wallet_id",
        "veltrix_ledger_entries",
        ["wallet_id"],
    )
    op.create_index(
        "ix_veltrix_ledger_entries_type",
        "veltrix_ledger_entries",
        ["entry_type"],
    )

    op.create_table(
        "veltrix_usage_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "workflow_id",
            sa.Integer(),
            sa.ForeignKey("workflows.id"),
            nullable=True,
        ),
        sa.Column(
            "workflow_run_id",
            sa.Integer(),
            sa.ForeignKey("workflow_runs.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column(
            "ledger_entry_id",
            sa.Integer(),
            sa.ForeignKey("veltrix_ledger_entries.id"),
            nullable=True,
        ),
        sa.Column(
            "channel", sa.String(length=32), nullable=False, server_default="web"
        ),
        sa.Column(
            "direction",
            sa.String(length=16),
            nullable=False,
            server_default="inbound",
        ),
        sa.Column(
            "duration_seconds", sa.Float(), nullable=False, server_default="0"
        ),
        sa.Column(
            "billed_minutes", sa.Float(), nullable=False, server_default="0"
        ),
        sa.Column(
            "llm_provider",
            sa.String(length=64),
            nullable=False,
            server_default="openai",
        ),
        sa.Column(
            "stt_provider",
            sa.String(length=64),
            nullable=False,
            server_default="deepgram",
        ),
        sa.Column(
            "tts_provider",
            sa.String(length=64),
            nullable=False,
            server_default="elevenlabs",
        ),
        sa.Column("telephony_provider", sa.String(length=64), nullable=True),
        sa.Column(
            "provider_cost_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "platform_fee_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "markup_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "total_charge_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "pricing_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_usage_records_org_id",
        "veltrix_usage_records",
        ["organization_id"],
    )

    op.create_table(
        "veltrix_payment_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "order_uuid", sa.String(length=64), nullable=False, unique=True
        ),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("gateway", sa.String(length=48), nullable=False),
        sa.Column("external_session_id", sa.String(length=160), nullable=True),
        sa.Column("amount_millicents", sa.BigInteger(), nullable=False),
        sa.Column(
            "currency", sa.String(length=8), nullable=False, server_default="USD"
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "invoice_number", sa.String(length=64), nullable=False, unique=True
        ),
        sa.Column("payment_method_summary", sa.String(length=64), nullable=True),
        sa.Column(
            "ledger_entry_id",
            sa.Integer(),
            sa.ForeignKey("veltrix_ledger_entries.id"),
            nullable=True,
        ),
        sa.Column("dispute_status", sa.String(length=32), nullable=True),
        sa.Column("dispute_notes", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_payment_orders_org_id",
        "veltrix_payment_orders",
        ["organization_id"],
    )

    op.create_table(
        "veltrix_pricing_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "config_key",
            sa.String(length=64),
            nullable=False,
            unique=True,
            server_default="default",
        ),
        sa.Column(
            "currency", sa.String(length=8), nullable=False, server_default="USD"
        ),
        sa.Column(
            "platform_fee_per_min_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="2500",
        ),
        sa.Column(
            "markup_percent", sa.Float(), nullable=False, server_default="35.0"
        ),
        sa.Column(
            "minimum_call_seconds",
            sa.Integer(),
            nullable=False,
            server_default="15",
        ),
        sa.Column(
            "billing_increment_seconds",
            sa.Integer(),
            nullable=False,
            server_default="6",
        ),
        sa.Column(
            "starter_credit_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="500000",
        ),
        sa.Column(
            "minimum_balance_to_start_millicents",
            sa.BigInteger(),
            nullable=False,
            server_default="15000",
        ),
        sa.Column(
            "provider_rates_per_min_millicents",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "provider_catalog",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "updated_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "veltrix_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("phone_number", sa.String(length=48), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("company", sa.String(length=160), nullable=True),
        sa.Column(
            "lead_status",
            sa.String(length=32),
            nullable=False,
            server_default="new",
        ),
        sa.Column(
            "source",
            sa.String(length=64),
            nullable=False,
            server_default="manual",
        ),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "assigned_workflow_id",
            sa.Integer(),
            sa.ForeignKey("workflows.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "last_call_run_id",
            sa.Integer(),
            sa.ForeignKey("workflow_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("last_contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "custom_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_contacts_org_phone",
        "veltrix_contacts",
        ["organization_id", "phone_number"],
    )

    op.create_table(
        "veltrix_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_email", sa.String(length=160), nullable=True),
        sa.Column("action", sa.String(length=96), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_audit_logs_org_id",
        "veltrix_audit_logs",
        ["organization_id"],
    )
    op.create_index(
        "ix_veltrix_audit_logs_action",
        "veltrix_audit_logs",
        ["action"],
    )

    op.create_table(
        "veltrix_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.String(length=24),
            nullable=False,
            server_default="info",
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "is_read",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("action_url", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_veltrix_notifications_org_id",
        "veltrix_notifications",
        ["organization_id"],
    )

    # Immutable ledger guard: PostgreSQL trigger preventing UPDATE or DELETE on veltrix_ledger_entries
    op.execute(
        """
        CREATE OR REPLACE FUNCTION veltrix_prevent_ledger_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'veltrix_ledger_entries is an immutable financial ledger; % is prohibited', TG_OP;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_veltrix_ledger_immutable
        BEFORE UPDATE OR DELETE ON veltrix_ledger_entries
        FOR EACH ROW EXECUTE FUNCTION veltrix_prevent_ledger_mutation()
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_veltrix_ledger_immutable ON veltrix_ledger_entries"
    )
    op.execute("DROP FUNCTION IF EXISTS veltrix_prevent_ledger_mutation()")
    op.drop_table("veltrix_notifications")
    op.drop_table("veltrix_audit_logs")
    op.drop_table("veltrix_contacts")
    op.drop_table("veltrix_pricing_configs")
    op.drop_table("veltrix_payment_orders")
    op.drop_table("veltrix_usage_records")
    op.drop_table("veltrix_ledger_entries")
    op.drop_table("veltrix_wallets")
    op.drop_table("veltrix_password_reset_tokens")
    op.drop_table("veltrix_workspace_members")
    op.drop_table("veltrix_workspace_profiles")
