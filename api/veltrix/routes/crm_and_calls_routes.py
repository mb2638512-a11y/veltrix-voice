"""VELTRIX AI Contact & Lead CRM + Call History, Transcripts, Recordings & Analytics Routes."""

import csv
import io
from datetime import UTC, datetime
from typing import Annotated, Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select

from api.db import db_client
from api.db.models import WorkflowModel, WorkflowRunModel
from api.services.storage import storage_fs
from api.veltrix.deps import TenantContext, get_tenant_context, require_roles
from api.veltrix.models import (
    VeltrixAuditLogModel,
    VeltrixContactModel,
    VeltrixUsageRecordModel,
)
from api.veltrix.services.billing_engine import (
    ensure_org_wallet_and_profile,
    millicents_to_usd,
)

router = APIRouter(prefix="/veltrix", tags=["veltrix-crm-calls"])

LeadStatusType = Literal[
    "new",
    "contacted",
    "qualified",
    "booked",
    "follow_up",
    "closed_won",
    "do_not_call",
]


class CreateContactPayload(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    phone_number: str = Field(min_length=5, max_length=48)
    email: Optional[str] = Field(default=None, max_length=160)
    company: Optional[str] = Field(default=None, max_length=160)
    lead_status: LeadStatusType = "new"
    source: str = Field(default="manual", max_length=64)
    tags: List[str] = Field(default_factory=list)
    notes: Optional[str] = Field(default=None, max_length=4000)
    assigned_workflow_id: Optional[int] = None


class UpdateContactPayload(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    phone_number: Optional[str] = Field(default=None, min_length=5, max_length=48)
    email: Optional[str] = None
    company: Optional[str] = None
    lead_status: Optional[LeadStatusType] = None
    tags: Optional[List[str]] = None
    notes: Optional[str] = None
    assigned_workflow_id: Optional[int] = None


@router.get("/contacts")
async def list_contacts(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """List contacts & leads strictly scoped to the workspace."""
    async with db_client.async_session() as session:
        stmt = select(VeltrixContactModel).where(
            VeltrixContactModel.organization_id == ctx.organization_id
        )
        if status and status != "all":
            stmt = stmt.where(VeltrixContactModel.lead_status == status)
        if q:
            like_q = f"%{q.strip()}%"
            stmt = stmt.where(
                VeltrixContactModel.full_name.ilike(like_q)
                | VeltrixContactModel.phone_number.ilike(like_q)
                | VeltrixContactModel.email.ilike(like_q)
                | VeltrixContactModel.company.ilike(like_q)
            )
        stmt = stmt.order_by(desc(VeltrixContactModel.created_at)).limit(300)
        res = await session.execute(stmt)
        rows = res.scalars().all()

        counts_res = await session.execute(
            select(
                VeltrixContactModel.lead_status, func.count(VeltrixContactModel.id)
            )
            .where(VeltrixContactModel.organization_id == ctx.organization_id)
            .group_by(VeltrixContactModel.lead_status)
        )
        status_counts = {k: int(v) for k, v in counts_res.all()}

        return {
            "status_counts": status_counts,
            "contacts": [
                {
                    "id": c.id,
                    "full_name": c.full_name,
                    "phone_number": c.phone_number,
                    "email": c.email,
                    "company": c.company,
                    "lead_status": c.lead_status,
                    "source": c.source,
                    "tags": c.tags or [],
                    "notes": c.notes,
                    "assigned_workflow_id": c.assigned_workflow_id,
                    "last_call_run_id": c.last_call_run_id,
                    "last_contacted_at": (
                        c.last_contacted_at.isoformat() if c.last_contacted_at else None
                    ),
                    "created_at": c.created_at.isoformat(),
                }
                for c in rows
            ],
        }


@router.post("/contacts")
async def create_contact(
    payload: CreateContactPayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    # Validate cross-FK ownership if assigned_workflow_id is supplied
    if payload.assigned_workflow_id is not None:
        wf = await db_client.get_workflow(
            payload.assigned_workflow_id, organization_id=ctx.organization_id
        )
        if wf is None:
            raise HTTPException(
                status_code=404, detail="Assigned voice agent not found in your workspace."
            )

    async with db_client.async_session() as session:
        async with session.begin():
            contact = VeltrixContactModel(
                organization_id=ctx.organization_id,
                full_name=payload.full_name.strip(),
                phone_number=payload.phone_number.strip(),
                email=payload.email.strip() if payload.email else None,
                company=payload.company.strip() if payload.company else None,
                lead_status=payload.lead_status,
                source=payload.source,
                tags=payload.tags,
                notes=payload.notes,
                assigned_workflow_id=payload.assigned_workflow_id,
            )
            session.add(contact)
            await session.flush()
            return {"ok": True, "id": contact.id, "full_name": contact.full_name}


@router.patch("/contacts/{contact_id}")
async def update_contact(
    contact_id: int,
    payload: UpdateContactPayload,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    if payload.assigned_workflow_id is not None:
        wf = await db_client.get_workflow(
            payload.assigned_workflow_id, organization_id=ctx.organization_id
        )
        if wf is None:
            raise HTTPException(
                status_code=404, detail="Assigned voice agent not found in your workspace."
            )

    async with db_client.async_session() as session:
        async with session.begin():
            res = await session.execute(
                select(VeltrixContactModel).where(
                    VeltrixContactModel.id == contact_id,
                    VeltrixContactModel.organization_id == ctx.organization_id,
                )
            )
            contact = res.scalar_one_or_none()
            if contact is None:
                raise HTTPException(status_code=404, detail="Contact not found.")

            for field in (
                "full_name",
                "phone_number",
                "email",
                "company",
                "lead_status",
                "tags",
                "notes",
                "assigned_workflow_id",
            ):
                val = getattr(payload, field)
                if val is not None:
                    setattr(contact, field, val)
            contact.updated_at = datetime.now(UTC)
            return {"ok": True, "id": contact.id, "lead_status": contact.lead_status}


@router.delete("/contacts/{contact_id}")
async def delete_contact(
    contact_id: int,
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
) -> Dict[str, Any]:
    async with db_client.async_session() as session:
        async with session.begin():
            res = await session.execute(
                select(VeltrixContactModel).where(
                    VeltrixContactModel.id == contact_id,
                    VeltrixContactModel.organization_id == ctx.organization_id,
                )
            )
            contact = res.scalar_one_or_none()
            if contact is None:
                raise HTTPException(status_code=404, detail="Contact not found.")
            await session.delete(contact)
            return {"ok": True}


@router.post("/contacts/import-csv")
async def import_contacts_csv(
    ctx: Annotated[TenantContext, Depends(require_roles(["owner", "admin", "operator"]))],
    file: UploadFile = File(...),
) -> Dict[str, Any]:
    """Bulk CSV lead import (`full_name`, `phone_number`, `email`, `company`, `notes`)."""
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV exceeds 2 MB limit.")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8", errors="replace")))
    imported = 0
    async with db_client.async_session() as session:
        async with session.begin():
            for row in reader:
                if imported >= 1000:
                    break
                name = (row.get("full_name") or row.get("name") or "").strip()
                phone = (row.get("phone_number") or row.get("phone") or "").strip()
                if not name or not phone:
                    continue
                session.add(
                    VeltrixContactModel(
                        organization_id=ctx.organization_id,
                        full_name=name[:160],
                        phone_number=phone[:48],
                        email=(row.get("email") or "").strip()[:160] or None,
                        company=(row.get("company") or "").strip()[:160] or None,
                        lead_status="new",
                        source="csv_import",
                        notes=(row.get("notes") or "").strip()[:2000] or None,
                    )
                )
                imported += 1
    return {"ok": True, "imported_count": imported}


@router.get("/calls")
async def list_workspace_calls(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    limit: int = Query(default=50, ge=1, le=200),
) -> Dict[str, Any]:
    """List workspace call history, transcripts, recording availability (respecting privacy policy), and analytics."""
    async with db_client.async_session() as session:
        profile, _ = await ensure_org_wallet_and_profile(
            session, organization_id=ctx.organization_id
        )
        res = await session.execute(
            select(WorkflowRunModel, WorkflowModel.name, VeltrixUsageRecordModel)
            .join(WorkflowModel, WorkflowModel.id == WorkflowRunModel.workflow_id)
            .outerjoin(
                VeltrixUsageRecordModel,
                VeltrixUsageRecordModel.workflow_run_id == WorkflowRunModel.id,
            )
            .where(WorkflowModel.organization_id == ctx.organization_id)
            .order_by(desc(WorkflowRunModel.created_at))
            .limit(limit)
        )
        rows = res.all()

        calls = []
        total_completed = 0
        total_duration = 0.0
        for run, wf_name, usage in rows:
            dur = float((run.usage_info or {}).get("call_duration_seconds") or 0.0)
            if usage and usage.duration_seconds:
                dur = float(usage.duration_seconds)
            if run.is_completed:
                total_completed += 1
                total_duration += dur

            rec_signed = None
            if profile.recording_enabled and run.recording_url:
                rec_signed = await storage_fs.aget_signed_url(
                    run.recording_url, force_inline=True
                )

            transcript = (run.logs or {}).get("transcript") or []
            calls.append(
                {
                    "id": run.id,
                    "name": run.name,
                    "workflow_id": run.workflow_id,
                    "agent_name": wf_name,
                    "mode": run.mode,
                    "direction": run.call_type or "inbound",
                    "state": (
                        run.state.value
                        if hasattr(run.state, "value")
                        else str(run.state or "completed")
                    ),
                    "is_completed": bool(run.is_completed),
                    "duration_seconds": round(dur, 1),
                    "charge_usd": (
                        millicents_to_usd(usage.total_charge_millicents)
                        if usage
                        else 0.0
                    ),
                    "recording_permitted": bool(profile.recording_enabled),
                    "recording_url": rec_signed,
                    "transcript": transcript,
                    "gathered_context": run.gathered_context or {},
                    "initial_context": run.initial_context or {},
                    "created_at": run.created_at.isoformat() if run.created_at else None,
                }
            )

        return {
            "recording_policy_enabled": bool(profile.recording_enabled),
            "retention_days": profile.retention_days,
            "analytics": {
                "total_calls": len(calls),
                "completed_calls": total_completed,
                "completion_rate_pct": (
                    round((total_completed / len(calls)) * 100.0, 1) if calls else 0.0
                ),
                "average_duration_seconds": (
                    round(total_duration / total_completed, 1)
                    if total_completed > 0
                    else 0.0
                ),
                "total_duration_minutes": round(total_duration / 60.0, 2),
            },
            "calls": calls,
        }
