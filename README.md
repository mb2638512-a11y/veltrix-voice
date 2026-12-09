# VELTRIX AI — AI Voice Automation Platform

**VELTRIX AI** (`veltrix-ai`) is a multi-tenant, pay-as-you-go **AI Voice Automation SaaS Platform** built for clinics, hotels, restaurants, academies, real estate teams, and general businesses.

> Original repository README preserved at [`docs/ORIGINAL_REPO_README.md`](docs/ORIGINAL_REPO_README.md). Third-party upstream licenses and commit attributions are documented in [`NOTICE.md`](NOTICE.md) and [`LICENSE`](LICENSE).

---

## Reference Repositories Evaluated & Integrated

| Repository | Commit Inspected | License | Role in VELTRIX AI |
| :--- | :--- | :--- | :--- |
| `dograh-hq/dograh` (+ `dograh-hq/pipecat`) | `4d958dd832f2642cb4af29be78dd2c00aad7ac0f` / `96aaecdf69c9b6289109de15e99e7672bdab89d8` | BSD-2-Clause | **Primary foundation**: FastAPI + SQLAlchemy 2 async + PostgreSQL (`pgvector`) + Redis + Pipecat pipeline engine + ReactFlow visual conversation builder + 8 telephony adapters (`twilio`, `telnyx`, `vonage`, `plivo`, `exotel`, `cloudonix`, `vobiz`, `ari`). |
| `livekit/agents` | `3eaf22731c6311d092174bf0c217769db459d408` | Apache-2.0 | Evaluated in `vendor/references/livekit-agents`; not duplicated onto Dograh's Pipecat worker runtime to avoid competing agent execution loops. |
| `livekit/livekit` | `76a59f12d49e39937b75e19ec9bdc16c7b0a30d3` | Apache-2.0 | Evaluated in `vendor/references/livekit`; optional external SFU WebRTC cluster supported via VELTRIX's LiveKit Room Token & Transport adapter (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`). |
| `pipecat-ai/pipecat` | `d11d5ea762c8c751c8092da56846598312f00d0d` | BSD-2-Clause | Evaluated in `vendor/references/pipecat`; capabilities supplied via `pipecat/` runtime package without duplicating providers. |

---

## Architecture & Separation of Original VELTRIX Code

- **Original VELTRIX Backend (`api/veltrix/`)**:
  - `models.py` & `api/alembic/versions/veltrix_0001_saas.py`: Multi-tenant `veltrix_workspace_profiles`, `veltrix_workspace_members` (RBAC), `veltrix_wallets`, `veltrix_ledger_entries` (guarded by PostgreSQL immutability trigger `veltrix_ledger_immutable_trg`), `veltrix_usage_records`, `veltrix_pricing_configs`, `veltrix_payment_orders`, `veltrix_contacts`, `veltrix_notifications`, `veltrix_password_reset_tokens`, and `veltrix_audit_logs`.
  - `services/billing_engine.py`: Integer millicent ($0.00001) wallet accounting, `SELECT ... FOR UPDATE` row-level locking, idempotent call metering, low-balance notifications, and zero-balance auto-stop enforcement.
  - `payments/adapter.py`: Gateway-agnostic payment interface (`StripeCheckoutAdapter`, `CustomHmacWebhookAdapter`, `SandboxInstantAdapter`) with strict raw-card rejection (`assert_no_raw_card_data`) and HMAC webhook signature verification.
  - `templates/catalog.py` & `services/voice_simulator.py`: 6 industry templates, 8-step guided workflow generator, Knowledge Base grounded browser voice simulator, and LiveKit room token minting.
  - `routes/*`: Public catalog & password-reset routes, multi-tenant workspace & RBAC routes, 8-step wizard & Voice Lab routes, CRM & Call History routes, Wallet/Invoices/CSV routes, and `Depends(get_superuser)` Super-Admin Console routes.
- **VELTRIX Next.js 15 Frontend (`ui/src/`)**:
  - Public Landing & Pay-As-You-Go Pricing (`/`), Auth (`/auth/login`, `/auth/signup`, `/auth/reset-password`), Operations Dashboard (`/dashboard`), 8-Step Guided Setup (`/setup`), Browser Voice Lab (`/voice-lab`), Visual Workflow Builder (`/workflow`), Knowledge Base (`/files`), Telephony (`/telephony-configurations`), Campaigns (`/campaigns`), Call History & Transcripts (`/calls`), Contacts & Lead CRM (`/contacts`), Prepaid Wallet & Billing (`/wallet`), Workspace & Privacy Settings (`/workspace-settings`), Help Center (`/help`), and Super-Admin Console (`/admin`).

---

## Quick Start & Deployment

### 1. Local Self-Contained Stack (Zero Docker Required)
```bash
# Start embedded PostgreSQL 16 + pgvector, Redis, Alembic migrations, seeds, and FastAPI on 0.0.0.0:8000
/tmp/veltrix-venv/bin/python scripts/run_veltrix_backend.py

# Build & start Next.js 15 frontend on 0.0.0.0:3000 (proxies /api/v1/* to FastAPI)
cd ui
BACKEND_URL=http://127.0.0.1:8000 NODE_OPTIONS="--max-old-space-size=2560" npm run build
BACKEND_URL=http://127.0.0.1:8000 npx next start -H 0.0.0.0 -p 3000
```

### 2. Production Docker / Cloud Deployment
Use `docker-compose.yaml` (PostgreSQL `pgvector`, Redis, MinIO/S3, FastAPI, ARI/Telephony workers, Next.js UI) and configure environment secrets in `.env`:
- `DATABASE_URL`, `REDIS_URL`, `OSS_JWT_SECRET`, `VELTRIX_MASTER_KEY`
- **AI / Voice Providers**: `OPENAI_API_KEY`, `DEEPGRAM_API_KEY`, `ELEVENLABS_API_KEY` (or workspace-scoped keys in `/provider-connections`)
- **Telephony Carriers**: Twilio, Telnyx, Vonage, Plivo, or SIP credentials in `/telephony-configurations`
- **Payments**: `VELTRIX_ENABLE_SANDBOX_PAYMENTS=false`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`
- **Optional LiveKit SFU**: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`

### Default Seeded Accounts (Local Sandbox)
- **Super-Admin Console (`/admin`)**: `admin@veltrix.ai` / `VeltrixAdmin2026!`
- **Demo Customer Workspace (`/dashboard`)**: `demo@veltrix.ai` / `VeltrixDemo2026!`

### Run Automated Security & Billing Tests
```bash
DATABASE_URL="postgresql+asyncpg://postgres:@/postgres?host=/home/user/veltrix-voice/.runtime/pgdata" \
VELTRIX_TEST_DB_URL="postgresql+asyncpg://postgres:@/postgres?host=/home/user/veltrix-voice/.runtime/pgdata" \
REDIS_URL="redis://127.0.0.1:16379/0" \
PYTHONPATH=/home/user/veltrix-voice:/home/user/veltrix-voice/pipecat/src \
/tmp/veltrix-venv/bin/pytest api/tests/test_veltrix_saas.py -o addopts="" -v
```
