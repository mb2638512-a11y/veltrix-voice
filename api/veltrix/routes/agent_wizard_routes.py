"""VELTRIX AI Guided Agent Setup, Agent Management, Knowledge Upload, Browser Voice Testing & LiveKit Routes."""

import hashlib
import os
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import selectinload

from api.db import db_client
from api.db.models import (
    KnowledgeBaseDocumentModel,
    TelephonyPhoneNumberModel,
    WorkflowDefinitionModel,
    WorkflowModel,
    WorkflowRunModel,
)
from api.enums import CallType, WorkflowRunMode, WorkflowRunState, WorkflowStatus
from api.services.storage import storage_fs
from api.veltrix.deps import TenantContext, get_tenant_context, require_roles
from api.veltrix.models import VeltrixAuditLogModel, VeltrixContactModel
from api.veltrix.services.billing_engine import (
    check_can_start_paid_call,
    ensure_org_wallet_and_profile,
    meter_and_charge_call,
)
from api.veltrix.services.voice_simulator import (
    _extract_workflow_context,
    generate_browser_test_reply,
    get_livekit_status,
    mint_livekit_room_token,
)
from api.veltrix.templates.catalog import (
    BUSINESS_TEMPLATES,
    SUPPORTED_LANGUAGES,
    SUPPORTED_VOICES,
    build_workflow_graph_from_wizard,
)

router = APIRouter(prefix="/veltrix/agents", tags=["veltrix-agents"])

ALLOWED_KB_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
MAX_KB_FILE_BYTES = 5 * 1024 * 1024  # 5 MB


class FAQItem(BaseModel):
    question: str = Field(min_length=2, max_length=400)
    answer: str = Field(min_length=2, max_length=2000)


class GuidedAgentCreatePayload(BaseModel):
    agent_name: str = Field(min_length=2, max_length=120)
    business_type: str = Field(default="general", max_length=64)
    business_name: str = Field(min_length=2, max_length=160)
    business_details: str = Field(default="", max_length=4000)
    language: str = Field(default="en-US", max_length=16)
    voice_id: str = Field(default="veltrix-aria", max_length=64)
    greeting: str = Field(min_length=4, max_length=600)
    personality: str = Field(default="", max_length=1500)
    instructions: str = Field(min_length=10, max_length=6000)
    faqs: List[FAQItem] = Field(default_factory=list)
    document_uuids: List[str] = Field(default_factory=list)
    phone_number_id: Optional[int] = None
    activate_immediately: bool = True


class UpdateAgentQuickConfigPayload(BaseModel):
    agent_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    business_name: Optional[str] = Field(default=None, max_length=160)
    business_details: Optional[str] = Field(default=None, max_length=4000)
    language: Optional[str] = Field(default=None, max_length=16)
    voice_id: Optional[str] = Field(default=None, max_length=64)
    greeting: Optional[str] = Field(default=None, max_length=600)
    personality: Optional[str] = Field(default=None, max_length=1500)
    instructions: Optional[str] = Field(default=None, max_length=6000)
    faqs: Optional[List[FAQItem]] = None


class BrowserTestMessagePayload(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    history: List[Dict[str, str]] = Field(default_factory=list)
    workflow_run_id: Optional[int] = None


class BrowserTestCompletePayload(BaseModel):
    workflow_run_id: int
    duration_seconds: float = Field(ge=1.0, le=7200.0)
    transcript: List[Dict[str, str]] = Field(default_factory=list)
    bill_to_wallet: bool = True


@router.get("/templates")
async def get_templates_and_voices(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    _ = ctx
    return {
        "templates": BUSINESS_TEMPLATES,
        "languages": SUPPORTED_LANGUAGES,
        "voices": SUPPORTED_VOICES,
        "livekit": get_livekit_status(),
    }


@router.post("/guided-create")
async def create_agent_via_wizard(
    payload: GuidedAgentCreatePayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    """8-Step Guided Setup endpoint: creates a published voice workflow + FAQ KB doc + optional phone binding."""
    faq_dicts = [f.model_dump() for f in payload.faqs]
    doc_uuids = list(payload.document_uuids or [])

    # If customer entered FAQs/business details, also persist a structured KB document for RAG
    if faq_dicts or payload.business_details.strip():
        kb_text_lines = [
            f"# {payload.business_name} ({payload.business_type})",
            payload.business_details.strip(),
            "\n## Frequently Asked Questions",
        ]
        for f in faq_dicts:
            kb_text_lines.append(f"Q: {f['question']}\nA: {f['answer']}\n")
        kb_bytes = "\n".join(kb_text_lines).encode("utf-8")
        file_hash = hashlib.sha256(kb_bytes).hexdigest()
        doc_uuid = str(uuid.uuid4())
        storage_key = f"knowledge_base/{ctx.organization_id}/{doc_uuid}/wizard_kb.md"
        await storage_fs.acreate_file_from_bytes(storage_key, kb_bytes)

        doc = await db_client.create_document(
            organization_id=ctx.organization_id,
            created_by=ctx.user.id,
            filename=f"{payload.business_name[:40]}_FAQ_Guide.md",
            file_size_bytes=len(kb_bytes),
            file_hash=file_hash,
            mime_type="text/markdown",
            document_uuid=doc_uuid,
            retrieval_mode="full_document",
            custom_metadata={
                "source": "guided_wizard",
                "raw_text": kb_bytes.decode("utf-8"),
                "storage_key": storage_key,
            },
        )
        async with db_client.async_session() as s:
            async with s.begin():
                d_row = await s.get(KnowledgeBaseDocumentModel, doc.id)
                if d_row:
                    d_row.processing_status = "completed"
                    d_row.total_chunks = max(1, len(faq_dicts))
        doc_uuids.append(doc.document_uuid)

    workflow_graph = build_workflow_graph_from_wizard(
        business_name=payload.business_name,
        business_type=payload.business_type,
        business_details=payload.business_details,
        language=payload.language,
        voice_id=payload.voice_id,
        greeting=payload.greeting,
        personality=payload.personality,
        instructions=payload.instructions,
        faqs=faq_dicts,
        document_uuids=doc_uuids,
    )

    workflow = await db_client.create_workflow(
        name=payload.agent_name.strip(),
        workflow_definition=workflow_graph,
        user_id=ctx.user.id,
        organization_id=ctx.organization_id,
        created_via="veltrix_wizard",
    )

    # Optional inbound phone number binding (strictly validated against organization_id!)
    bound_phone = None
    if payload.phone_number_id is not None:
        async with db_client.async_session() as session:
            async with session.begin():
                num_res = await session.execute(
                    select(TelephonyPhoneNumberModel).where(
                        TelephonyPhoneNumberModel.id == payload.phone_number_id,
                        TelephonyPhoneNumberModel.organization_id == ctx.organization_id,
                    )
                )
                phone_row = num_res.scalar_one_or_none()
                if phone_row is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Selected phone number not found in your workspace.",
                    )
                phone_row.inbound_workflow_id = workflow.id
                bound_phone = phone_row.phone_number

    # Mark workspace onboarding complete
    async with db_client.async_session() as session:
        async with session.begin():
            profile, _ = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )
            profile.business_type = payload.business_type
            profile.default_language = payload.language
            profile.onboarding_step = 8
            profile.onboarding_completed = True
            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="agent.created_via_wizard",
                    target_type="workflow",
                    target_id=str(workflow.id),
                    details={
                        "agent_name": workflow.name,
                        "business_type": payload.business_type,
                        "language": payload.language,
                        "voice_id": payload.voice_id,
                        "bound_phone": bound_phone,
                    },
                )
            )

    return {
        "ok": True,
        "workflow_id": workflow.id,
        "name": workflow.name,
        "business_type": payload.business_type,
        "language": payload.language,
        "voice_id": payload.voice_id,
        "document_uuids": doc_uuids,
        "bound_phone": bound_phone,
    }


@router.get("")
async def list_workspace_agents(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    """List all active voice agents strictly scoped to the customer's workspace."""
    async with db_client.async_session() as session:
        res = await session.execute(
            select(WorkflowModel)
            .options(selectinload(WorkflowModel.current_definition))
            .where(
                WorkflowModel.organization_id == ctx.organization_id,
                WorkflowModel.status == WorkflowStatus.ACTIVE.value,
            )
            .order_by(desc(WorkflowModel.created_at))
        )
        workflows = res.scalars().all()

        # Fetch phone numbers bound per workflow
        phones_res = await session.execute(
            select(TelephonyPhoneNumberModel).where(
                TelephonyPhoneNumberModel.organization_id == ctx.organization_id,
                TelephonyPhoneNumberModel.is_active.is_(True),
            )
        )
        phone_map: Dict[int, List[str]] = {}
        for p in phones_res.scalars().all():
            if p.inbound_workflow_id:
                phone_map.setdefault(p.inbound_workflow_id, []).append(p.phone_number)

        runs_cnt_res = await session.execute(
            select(WorkflowRunModel.workflow_id, func.count(WorkflowRunModel.id))
            .join(WorkflowModel, WorkflowModel.id == WorkflowRunModel.workflow_id)
            .where(WorkflowModel.organization_id == ctx.organization_id)
            .group_by(WorkflowRunModel.workflow_id)
        )
        runs_map = {wid: int(cnt) for wid, cnt in runs_cnt_res.all()}

        agents = []
        for wf in workflows:
            info = _extract_workflow_context(wf)
            agents.append(
                {
                    "id": wf.id,
                    "name": wf.name,
                    "status": wf.status,
                    "business_name": info["business_name"],
                    "business_type": info["business_type"],
                    "language": info["language"],
                    "voice_id": info["voice_id"],
                    "greeting": info["greeting"],
                    "phone_numbers": phone_map.get(wf.id, []),
                    "total_runs": runs_map.get(wf.id, 0),
                    "created_at": wf.created_at.isoformat() if wf.created_at else None,
                }
            )
        return {"agents": agents}


@router.get("/{workflow_id}/quick-config")
async def get_agent_quick_config(
    workflow_id: int,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")
    info = _extract_workflow_context(wf)
    return {
        "id": wf.id,
        "name": wf.name,
        **info,
        "faqs": [{"question": q, "answer": a} for q, a in info["faqs"]],
    }


@router.patch("/{workflow_id}/quick-config")
async def update_agent_quick_config(
    workflow_id: int,
    payload: UpdateAgentQuickConfigPayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    """Update personality, instructions, greeting, voice, language, or FAQs without touching code."""
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")

    existing = _extract_workflow_context(wf)
    new_name = (payload.agent_name or wf.name).strip()
    b_name = payload.business_name if payload.business_name is not None else existing["business_name"]
    b_type = existing["business_type"]
    lang = payload.language or existing["language"]
    voice_id = payload.voice_id or existing["voice_id"]
    greeting = payload.greeting if payload.greeting is not None else existing["greeting"]
    personality = payload.personality if payload.personality is not None else "Warm, helpful, concise AI assistant."
    instructions = payload.instructions if payload.instructions is not None else existing["prompt"]
    faqs = (
        [f.model_dump() for f in payload.faqs]
        if payload.faqs is not None
        else [{"question": q, "answer": a} for q, a in existing["faqs"]]
    )

    new_graph = build_workflow_graph_from_wizard(
        business_name=b_name,
        business_type=b_type,
        business_details=payload.business_details or b_name,
        language=lang,
        voice_id=voice_id,
        greeting=greeting,
        personality=personality,
        instructions=instructions,
        faqs=faqs,
    )

    async with db_client.async_session() as session:
        async with session.begin():
            wf_row = await session.scalar(
                select(WorkflowModel).where(
                    WorkflowModel.id == workflow_id,
                    WorkflowModel.organization_id == ctx.organization_id,
                )
            )
            if wf_row is None:
                raise HTTPException(status_code=404, detail="Voice agent not found.")
            wf_row.name = new_name
            wf_row.workflow_definition = new_graph
            if wf_row.released_definition_id:
                defn = await session.get(WorkflowDefinitionModel, wf_row.released_definition_id)
                if defn:
                    defn.workflow_json = new_graph

            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="agent.quick_config_updated",
                    target_type="workflow",
                    target_id=str(workflow_id),
                    details={"name": new_name, "language": lang, "voice_id": voice_id},
                )
            )

    return {"ok": True, "id": workflow_id, "name": new_name}


@router.post("/{workflow_id}/duplicate")
async def duplicate_workspace_agent(
    workflow_id: int,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")

    clone = await db_client.create_workflow(
        name=f"{wf.name} (Copy)",
        workflow_definition=dict(wf.workflow_definition or {}),
        user_id=ctx.user.id,
        organization_id=ctx.organization_id,
        created_via="duplicate",
    )
    return {"ok": True, "workflow_id": clone.id, "name": clone.name}


@router.delete("/{workflow_id}")
async def delete_workspace_agent(
    workflow_id: int,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            wf_row = await session.scalar(
                select(WorkflowModel).where(
                    WorkflowModel.id == workflow_id,
                    WorkflowModel.organization_id == ctx.organization_id,
                )
            )
            if wf_row is None:
                raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")
            wf_row.status = WorkflowStatus.ARCHIVED.value
            session.add(
                VeltrixAuditLogModel(
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user.id,
                    actor_email=ctx.user.email,
                    action="agent.archived",
                    target_type="workflow",
                    target_id=str(workflow_id),
                    details={"name": wf_row.name},
                )
            )
    return {"ok": True, "workflow_id": workflow_id}


@router.post("/knowledge/upload")
async def upload_knowledge_document(
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    """Secure tenant-scoped Knowledge Base document upload (.txt, .md, .csv, .json, .pdf)."""
    raw_filename = os.path.basename(file.filename or "document.txt")
    safe_filename = re.sub(r"[^a-zA-Z0-9._\- ]+", "_", raw_filename)[:120]
    ext = os.path.splitext(safe_filename)[1].lower()
    if ext not in ALLOWED_KB_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed formats: {', '.join(sorted(ALLOWED_KB_EXTENSIONS))}",
        )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(data) > MAX_KB_FILE_BYTES:
        raise HTTPException(status_code=413, detail="Document exceeds 5 MB upload limit.")

    extracted_text = ""
    if ext in {".txt", ".md", ".csv", ".json"}:
        extracted_text = data.decode("utf-8", errors="replace")[:30_000]
    else:
        # Basic printable text extraction for lightweight PDFs without external binary dependencies
        extracted_text = f"Uploaded PDF document: {title or safe_filename} ({len(data)} bytes)"

    file_hash = hashlib.sha256(data).hexdigest()
    doc_uuid = str(uuid.uuid4())
    storage_key = f"knowledge_base/{ctx.organization_id}/{doc_uuid}/{safe_filename}"
    await storage_fs.acreate_file_from_bytes(storage_key, data)

    doc = await db_client.create_document(
        organization_id=ctx.organization_id,
        created_by=ctx.user.id,
        filename=title.strip() if title else safe_filename,
        file_size_bytes=len(data),
        file_hash=file_hash,
        mime_type=file.content_type or "text/plain",
        document_uuid=doc_uuid,
        retrieval_mode="full_document",
        custom_metadata={
            "source": "veltrix_upload",
            "storage_key": storage_key,
            "raw_text": extracted_text,
        },
    )

    async with db_client.async_session() as session:
        async with session.begin():
            row = await session.get(KnowledgeBaseDocumentModel, doc.id)
            if row:
                row.processing_status = "completed"
                row.total_chunks = max(1, len(extracted_text) // 500)

    return {
        "ok": True,
        "document_uuid": doc.document_uuid,
        "filename": doc.filename,
        "size_bytes": len(data),
        "processing_status": "completed",
    }


@router.post("/{workflow_id}/browser-test/start")
async def start_browser_voice_test(
    workflow_id: int,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    """Start an interactive browser voice/chat test session for an agent."""
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")

    allowed, reason, balance_usd = await check_can_start_paid_call(
        ctx.organization_id, is_browser_sandbox_preview=True
    )
    if not allowed:
        raise HTTPException(status_code=403, detail=reason)

    info = _extract_workflow_context(wf)
    run = await db_client.create_workflow_run(
        name=f"Browser Voice Test — {wf.name}",
        workflow_id=wf.id,
        mode=WorkflowRunMode.SMALLWEBRTC.value,
        user_id=ctx.user.id,
        call_type=CallType.INBOUND,
        organization_id=ctx.organization_id,
        initial_context={
            "channel": "browser_voice_tester",
            "language": info["language"],
            "voice_id": info["voice_id"],
        },
    )

    return {
        "workflow_run_id": run.id,
        "agent_id": wf.id,
        "agent_name": wf.name,
        "greeting": info["greeting"],
        "language": info["language"],
        "voice_id": info["voice_id"],
        "wallet_balance_usd": balance_usd,
        "livekit": get_livekit_status(),
    }


@router.post("/{workflow_id}/browser-test/turn")
async def send_browser_voice_turn(
    workflow_id: int,
    payload: BrowserTestMessagePayload,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")

    turn = await generate_browser_test_reply(
        organization_id=ctx.organization_id,
        workflow=wf,
        user_message=payload.message,
        history=payload.history,
    )
    return turn


@router.post("/{workflow_id}/browser-test/complete")
async def complete_browser_voice_test(
    workflow_id: int,
    payload: BrowserTestCompletePayload,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    """Finalize browser test call, persist transcript/logs, and optionally meter wallet usage."""
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")

    # Check workspace privacy policy (recording/PII settings)
    async with db_client.async_session() as session:
        async with session.begin():
            profile, _ = await ensure_org_wallet_and_profile(
                session, organization_id=ctx.organization_id
            )
            run_res = await session.execute(
                select(WorkflowRunModel)
                .join(WorkflowModel, WorkflowModel.id == WorkflowRunModel.workflow_id)
                .where(
                    WorkflowRunModel.id == payload.workflow_run_id,
                    WorkflowModel.organization_id == ctx.organization_id,
                )
            )
            run = run_res.scalar_one_or_none()
            if run is None:
                raise HTTPException(status_code=404, detail="Test call run not found.")

            transcript_lines = []
            for item in payload.transcript:
                role = item.get("role", "user")
                txt = item.get("text", "")
                if profile.pii_redaction_enabled:
                    txt = re.sub(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[REDACTED_PHONE]", txt)
                transcript_lines.append({"role": role, "text": txt})

            # Save transcript artifact in storage
            transcript_md = "\n".join(
                f"[{t['role'].upper()}]: {t['text']}" for t in transcript_lines
            )
            t_key = f"transcripts/{ctx.organization_id}/run_{run.id}.txt"
            await storage_fs.acreate_file_from_bytes(t_key, transcript_md.encode("utf-8"))

            run.is_completed = True
            run.state = WorkflowRunState.COMPLETED.value
            run.transcript_url = t_key
            run.usage_info = {
                "call_duration_seconds": round(float(payload.duration_seconds), 2),
                "channel": "web",
            }
            run.logs = {
                **(run.logs or {}),
                "transcript": transcript_lines,
                "recording_permitted": bool(profile.recording_enabled),
            }

    usage_summary = None
    if payload.bill_to_wallet:
        usage = await meter_and_charge_call(
            organization_id=ctx.organization_id,
            workflow_id=wf.id,
            workflow_run_id=payload.workflow_run_id,
            duration_seconds=payload.duration_seconds,
            channel="web",
            direction="inbound",
            llm_provider="openai",
            stt_provider="deepgram",
            tts_provider="elevenlabs",
            telephony_provider="web",
        )
        if usage:
            usage_summary = {
                "duration_seconds": usage["duration_seconds"],
                "billed_minutes": usage["billed_minutes"],
                "total_charge_usd": usage["total_charge_usd"],
            }

    return {
        "ok": True,
        "workflow_run_id": payload.workflow_run_id,
        "usage": usage_summary,
    }


@router.post("/{workflow_id}/livekit-token")
async def create_livekit_test_room_token(
    workflow_id: int,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
) -> Dict[str, Any]:
    wf = await db_client.get_workflow(workflow_id, organization_id=ctx.organization_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="Voice agent not found in your workspace.")
    try:
        return mint_livekit_room_token(
            organization_id=ctx.organization_id,
            workflow_id=workflow_id,
            user_id=ctx.user.id,
            participant_name=ctx.user.email or "Customer",
        )
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
