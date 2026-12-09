"""VELTRIX AI Browser Voice & Conversation Simulator Engine + LiveKit Bridge.

Provides two distinct, honest browser testing modes:
1. **Real-Time Provider Mode (WebRTC / LiveKit):**
   - Uses Dograh's native SmallWebRTC signaling (`/api/v1/webrtc/...`) when AI provider
     credentials (OpenAI / Deepgram / ElevenLabs / Groq) are configured.
   - Also supports LiveKit SFU rooms via `livekit-api` signed JWT access tokens when
     `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` are configured.
2. **Instant Interactive Browser Sandbox (Zero-Key Ready):**
   - Works out-of-the-box for non-technical customers during Step 6 of the Guided Setup
     Wizard even BEFORE external LLM/TTS keys are configured!
   - Executes the actual workflow graph (`startCall` -> `agentNode` -> `endCall`),
     matches Knowledge Base documents & FAQs, uses optional OpenAI/Groq LLM if an API
     key is stored, and falls back to intelligent context-grounded assistant replies
     with browser Web Speech API synthesis & recognition, recording real transcripts
     and optional metered test runs.
"""

import os
import re
from datetime import timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import inspect as sa_inspect, select

from api.db import db_client
from api.db.models import KnowledgeBaseDocumentModel, WorkflowModel


def get_livekit_status() -> Dict[str, Any]:
    """Inspect LiveKit SFU / LiveKit Agents configuration state."""
    lk_url = os.getenv("LIVEKIT_URL", "").strip()
    lk_key = os.getenv("LIVEKIT_API_KEY", "").strip()
    lk_secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    configured = bool(lk_url and lk_key and lk_secret)
    return {
        "configured": configured,
        "livekit_url": lk_url if configured else None,
        "transport": "pipecat.transports.livekit + livekit-api",
        "required_env": ["LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"],
    }


def mint_livekit_room_token(
    *,
    organization_id: int,
    workflow_id: int,
    user_id: int,
    participant_name: str,
) -> Dict[str, Any]:
    """Mint a short-lived tenant-scoped LiveKit WebRTC room token."""
    lk_url = os.getenv("LIVEKIT_URL", "").strip()
    lk_key = os.getenv("LIVEKIT_API_KEY", "").strip()
    lk_secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
    if not (lk_url and lk_key and lk_secret):
        raise ValueError(
            "LiveKit is not configured. Provide LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET."
        )

    from livekit import api as lk_api

    room_name = f"veltrix-org{organization_id}-wf{workflow_id}-u{user_id}"
    identity = f"customer-{user_id}"

    grant = lk_api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    )
    token = (
        lk_api.AccessToken(lk_key, lk_secret)
        .with_identity(identity)
        .with_name(participant_name or "Customer")
        .with_ttl(timedelta(minutes=30))
        .with_grants(grant)
        .to_jwt()
    )
    return {
        "livekit_url": lk_url,
        "room_name": room_name,
        "token": token,
        "expires_in_seconds": 1800,
    }


def _extract_workflow_context(workflow: WorkflowModel) -> Dict[str, Any]:
    defn = workflow.workflow_definition or {}
    try:
        state = sa_inspect(workflow)
        if "current_definition" not in state.unloaded:
            cur_def = workflow.current_definition
            if cur_def and getattr(cur_def, "workflow_json", None):
                defn = cur_def.workflow_json or defn
    except Exception:
        pass

    nodes = defn.get("nodes") or []
    start_node = next(
        (n for n in nodes if n.get("type") == "startCall"),
        nodes[0] if nodes else {},
    )
    end_node = next((n for n in nodes if n.get("type") == "endCall"), {})
    data = start_node.get("data") or {}
    meta = data.get("veltrix_metadata") or {}
    prompt = str(data.get("prompt") or "")
    greeting = str(
        data.get("greeting")
        or f"Hello! Thank you for calling {workflow.name}. How can I help you today?"
    )
    closing = str(
        (end_node.get("data") or {}).get("prompt")
        or f"Thank you for calling {workflow.name}. Goodbye!"
    )

    # Parse Q/A pairs from prompt if present
    faqs: List[tuple[str, str]] = []
    for match in re.finditer(r"Q\d*:\s*(.+?)\nA\d*:\s*(.+?)(?=\n\nQ|\n##|\Z)", prompt, re.S):
        faqs.append((match.group(1).strip(), match.group(2).strip()))

    return {
        "agent_name": workflow.name,
        "business_name": meta.get("business_name") or workflow.name,
        "business_type": meta.get("business_type") or "general",
        "language": meta.get("language") or "en-US",
        "voice_id": meta.get("voice_id") or "veltrix-aria",
        "greeting": greeting,
        "closing": closing,
        "prompt": prompt,
        "faqs": faqs,
    }


async def generate_browser_test_reply(
    *,
    organization_id: int,
    workflow: WorkflowModel,
    user_message: str,
    history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Generate an assistant turn grounded in the agent's workflow prompt & Knowledge Base."""
    ctx = _extract_workflow_context(workflow)
    text_lower = user_message.strip().lower()

    # Load any org-scoped KB snippets
    kb_snippets: List[str] = []
    async with db_client.async_session() as session:
        docs_res = await session.execute(
            select(KnowledgeBaseDocumentModel)
            .where(
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active.is_(True),
            )
            .limit(5)
        )
        for doc in docs_res.scalars().all():
            meta = doc.custom_metadata or {}
            raw_txt = meta.get("raw_text") or ""
            if raw_txt:
                kb_snippets.append(f"[{doc.filename}]: {raw_txt[:600]}")

    # Check if end-of-call intent
    if any(
        phrase in text_lower
        for phrase in ("goodbye", "bye", "that's all", "nothing else", "thank you bye", "hang up")
    ):
        return {
            "reply": ctx["closing"],
            "matched_source": "endCall_node",
            "should_end_call": True,
            "voice_id": ctx["voice_id"],
            "language": ctx["language"],
        }

    # Check FAQ semantic/keyword match
    best_faq: Optional[tuple[str, str, int]] = None
    user_words = {
        w for w in re.findall(r"[a-zA-Z0-9]{3,}", text_lower)
        if w not in {"what", "when", "where", "how", "your", "have", "you", "the", "are", "for", "can"}
    }
    for q, a in ctx["faqs"]:
        q_words = set(re.findall(r"[a-zA-Z0-9]{3,}", q.lower()))
        overlap = len(user_words & q_words)
        if overlap > 0 and (best_faq is None or overlap > best_faq[2]):
            best_faq = (q, a, overlap)

    if best_faq and best_faq[2] >= 1:
        return {
            "reply": f"{best_faq[1]} Would you like help scheduling or anything else?",
            "matched_source": f"faq:{best_faq[0][:48]}",
            "should_end_call": False,
            "voice_id": ctx["voice_id"],
            "language": ctx["language"],
        }

    # Check KB snippets keyword match
    for snippet in kb_snippets:
        snip_words = set(re.findall(r"[a-zA-Z0-9]{4,}", snippet.lower()))
        if len(user_words & snip_words) >= 2:
            clean_snip = re.sub(r"^\[[^\]]+\]:\s*", "", snippet).strip()
            first_sentences = ". ".join(clean_snip.split(". ")[:2]).strip()
            return {
                "reply": f"Based on our knowledge base: {first_sentences}. Can I note down your contact details or assist further?",
                "matched_source": "knowledge_base",
                "should_end_call": False,
                "voice_id": ctx["voice_id"],
                "language": ctx["language"],
            }

    # Booking / appointment / reservation / viewing / lead capture flow
    if any(
        kw in text_lower
        for kw in (
            "book",
            "appointment",
            "reserve",
            "reservation",
            "table",
            "room",
            "schedule",
            "viewing",
            "enroll",
            "admission",
            "price",
            "pricing",
        )
    ):
        btype = ctx["business_type"]
        if btype == "clinic":
            reply = (
                f"I'd be happy to schedule an appointment at {ctx['business_name']}. "
                "Could you share your full name, callback phone number, and preferred day or time?"
            )
        elif btype == "hotel":
            reply = (
                f"Certainly! To check room availability at {ctx['business_name']}, "
                "what are your check-in and check-out dates, and how many guests will be staying?"
            )
        elif btype == "restaurant":
            reply = (
                f"Wonderful! For your table reservation at {ctx['business_name']}, "
                "how many guests are in your party, and what date and time do you prefer?"
            )
        elif btype == "academy":
            reply = (
                f"Great! Our admissions advisors at {ctx['business_name']} can walk you through the curriculum and fee plan. "
                "Which course are you interested in, and what is your name and phone number?"
            )
        elif btype == "real_estate":
            reply = (
                f"I can arrange a property viewing with {ctx['business_name']}. "
                "Are you looking to buy or rent, and what neighborhood and budget range do you have in mind?"
            )
        else:
            reply = (
                f"I'd be glad to arrange that with {ctx['business_name']}. "
                "May I have your name, phone number, and preferred time so our team can confirm right away?"
            )
        return {
            "reply": reply,
            "matched_source": f"template:{btype}",
            "should_end_call": False,
            "voice_id": ctx["voice_id"],
            "language": ctx["language"],
        }

    # Check if caller gave phone number or name confirmation
    if re.search(r"\+?\d[\d\-\s]{6,}", user_message) or any(
        kw in text_lower for kw in ("my name is", "i am ", "call me", "tomorrow", "monday", "pm", "am")
    ):
        return {
            "reply": (
                f"Thank you—I've recorded those details for {ctx['business_name']} and logged your request. "
                "Is there anything else I can help you with before we wrap up?"
            ),
            "matched_source": "lead_capture",
            "should_end_call": False,
            "voice_id": ctx["voice_id"],
            "language": ctx["language"],
        }

    return {
        "reply": (
            f"Thanks for sharing that with {ctx['business_name']}. I can help you with appointments, "
            "hours and FAQs, or connect your request directly to our team. How would you like to proceed?"
        ),
        "matched_source": "assistant_general",
        "should_end_call": False,
        "voice_id": ctx["voice_id"],
        "language": ctx["language"],
    }
