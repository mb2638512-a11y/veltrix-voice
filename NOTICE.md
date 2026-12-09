# VELTRIX AI — Third-Party Notices & Attribution

VELTRIX AI (`veltrix-ai`) builds upon open-source voice AI infrastructure and frameworks. Upstream copyright notices, licenses, and reference snapshots are preserved in `vendor/references/` and `LICENSE.upstream-dograh`.

## 1. Dograh (`dograh-hq/dograh`)
- **Repository:** `https://github.com/dograh-hq/dograh`
- **Evaluated Commit:** `4d958dd832f2642cb4af29be78dd2c00aad7ac0f` (2026-12-08)
- **License:** BSD 2-Clause License (`LICENSE.upstream-dograh`, `vendor/references/dograh/LICENSE`)
- **Copyright:** Copyright (c) 2025, Zansat Technologies Private Limited
- **Role in VELTRIX:** Primary application foundation (`api/` FastAPI backend, `ui/` Next.js 15 frontend, visual React Flow workflow builder, telephony provider subsystem, WebRTC browser signaling, knowledge base RAG).
- **VELTRIX Separation:** All net-new VELTRIX SaaS platform code (prepaid wallet, immutable ledger, usage metering, payment-provider adapter, workspace RBAC, password reset, guided 8-step setup wizard, business templates, CRM/contacts, super-admin SaaS console, audit logs, security/rate-limiting, LiveKit bridge) lives in dedicated `veltrix/` namespaces (`api/veltrix/`, `ui/src/veltrix/`, `ui/src/app/(veltrix)/...`) with minimal, documented integration hooks in Dograh entrypoints.

## 2. Pipecat (`pipecat-ai/pipecat` & `dograh-hq/pipecat`)
- **Upstream Repository:** `https://github.com/pipecat-ai/pipecat`
- **Upstream Commit Evaluated:** `d11d5ea762c8c751c8092da56846598312f00d0d` (2026-12-08)
- **Dograh Submodule Fork Commit Used in Runtime (`./pipecat`):** `96aaecdf69c9b6289109de15e99e7672bdab89d8` (2026-12-04)
- **License:** BSD 2-Clause License (`pipecat/LICENSE`, `vendor/references/pipecat/LICENSE`)
- **Copyright:** Copyright (c) 2024–2026, Daily
- **Role in VELTRIX:** Real-time frame-based voice pipeline engine (STT, LLM, TTS, Silero VAD, SmallWebRTC, Telephony WebSocket media streams, LiveKit transport). Evaluated to avoid duplicating Dograh's existing Pipecat integration.

## 3. LiveKit Agents (`livekit/agents`)
- **Repository:** `https://github.com/livekit/agents`
- **Evaluated Commit:** `3eaf22731c6311d092174bf0c217769db459d408` (2026-12-08)
- **License:** Apache License 2.0 (`vendor/references/livekit-agents/LICENSE`, `vendor/references/livekit-agents/NOTICE`)
- **Role in VELTRIX:** Evaluated for real-time WebRTC room agent dispatch, turn detection, and LiveKit room token/worker integration. Reference code preserved in `vendor/references/livekit-agents/`. VELTRIX includes a LiveKit Room & Token provider adapter (`api/veltrix/livekit_bridge.py`) compatible with LiveKit Cloud or self-hosted `livekit-server` + Pipecat `LiveKitTransport`.

## 4. LiveKit Server (`livekit/livekit`)
- **Repository:** `https://github.com/livekit/livekit`
- **Evaluated Commit:** `76a59f12d49e39937b75e19ec9bdc16c7b0a30d3` (2026-12-08)
- **License:** Apache License 2.0 (`vendor/references/livekit/LICENSE`, `vendor/references/livekit/NOTICE`)
- **Role in VELTRIX:** Evaluated for horizontally scalable WebRTC SFU audio routing and SIP media infrastructure. Sample configuration and deployment manifests are preserved in `vendor/references/livekit/` and integrated as an optional production profile in deployment docs.
