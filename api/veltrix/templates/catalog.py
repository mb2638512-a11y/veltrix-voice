"""VELTRIX AI Business Type Templates & Guided Setup Catalog.

Provides production-ready templates for:
1. Clinics & Healthcare (`clinic`)
2. Hotels & Hospitality (`hotel`)
3. Restaurants & Dining (`restaurant`)
4. Academies & Education (`academy`)
5. Real Estate & Property (`real_estate`)
6. General Business Receptionist (`general`)

Each template generates a valid Dograh/VELTRIX ReactFlow workflow graph
(`startCall` -> `agentNode` -> `endCall`) so agents created through the
8-Step Guided Setup Wizard immediately work in the visual workflow builder,
browser tester, text simulator, and telephony runtime!
"""

import uuid
from typing import Any, Dict, List

SUPPORTED_LANGUAGES: List[Dict[str, str]] = [
    {"code": "en-US", "name": "English (United States)", "region": "North America"},
    {"code": "en-GB", "name": "English (United Kingdom)", "region": "Europe"},
    {"code": "es-ES", "name": "Spanish (International)", "region": "Europe / LATAM"},
    {"code": "ar-AE", "name": "Arabic (Gulf / International)", "region": "MENA"},
    {"code": "ur-PK", "name": "Urdu / Bilingual English", "region": "South Asia"},
    {"code": "hi-IN", "name": "Hindi / Bilingual English", "region": "South Asia"},
    {"code": "fr-FR", "name": "French (France / Global)", "region": "Europe"},
    {"code": "de-DE", "name": "German (DACH)", "region": "Europe"},
]

SUPPORTED_VOICES: List[Dict[str, Any]] = [
    {
        "id": "veltrix-aria",
        "name": "Aria — Warm Executive",
        "gender": "feminine",
        "accent": "American Neutral",
        "provider": "elevenlabs",
        "provider_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "languages": ["en-US", "es-ES", "fr-FR", "de-DE"],
        "recommended_for": ["clinic", "hotel", "general"],
        "description": "Calm, reassuring, clear diction ideal for receptionists & concierge.",
    },
    {
        "id": "veltrix-marcus",
        "name": "Marcus — Advisory Specialist",
        "gender": "masculine",
        "accent": "British / International",
        "provider": "elevenlabs",
        "provider_voice_id": "pNInz6obpgDQGcFmaJgB",
        "languages": ["en-GB", "en-US", "ar-AE"],
        "recommended_for": ["real_estate", "academy", "general"],
        "description": "Confident, articulate consultative tone for sales & admissions.",
    },
    {
        "id": "veltrix-sofia",
        "name": "Sofia — Hospitality & Dining",
        "gender": "feminine",
        "accent": "Multilingual Warm",
        "provider": "deepgram",
        "provider_voice_id": "aura-asteria-en",
        "languages": ["en-US", "es-ES"],
        "recommended_for": ["restaurant", "hotel"],
        "description": "Ultra-low latency friendly voice tailored for high-volume reservations.",
    },
    {
        "id": "veltrix-zayd",
        "name": "Zayd — Multilingual Concierge",
        "gender": "masculine",
        "accent": "MENA / South Asia International",
        "provider": "openai",
        "provider_voice_id": "ash",
        "languages": ["en-US", "ar-AE", "ur-PK", "hi-IN"],
        "recommended_for": ["clinic", "real_estate", "academy"],
        "description": "Natural bilingual switching across English, Arabic, Urdu, and Hindi.",
    },
]

BUSINESS_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "clinic",
        "name": "Medical & Dental Clinic",
        "tagline": "Patient scheduling, triage routing, clinic hours & insurance FAQs",
        "icon": "Stethoscope",
        "accent_color": "emerald",
        "default_greeting": "Hello, thank you for calling {{business_name}}. I'm your virtual care coordinator. How may I assist you with appointments or clinic inquiries today?",
        "default_personality": "Empathetic, calm, HIPAA-mindful front-desk coordinator. Never diagnose medical conditions; escalate urgent symptoms immediately to emergency services.",
        "default_instructions": (
            "1. Greet the patient warmly and confirm whether they are a new or returning patient.\n"
            "2. For appointment requests, collect full name, callback phone number, preferred doctor/specialty, and preferred date/time window.\n"
            "3. Answer clinic hours, location, parking, and accepted insurance plans from the knowledge base.\n"
            "4. If the caller describes chest pain, severe bleeding, or an emergency, instruct them to dial local emergency services immediately and end the call politely."
        ),
        "sample_faqs": [
            {
                "question": "What are your clinic operating hours?",
                "answer": "We are open Monday through Saturday from 8:30 AM to 7:00 PM. Walk-ins are accepted before 5:00 PM.",
            },
            {
                "question": "Do I need to bring anything to my first visit?",
                "answer": "Please arrive 15 minutes early with a valid photo ID, your insurance card, and a list of current medications.",
            },
        ],
    },
    {
        "id": "hotel",
        "name": "Hotel & Hospitality",
        "tagline": "Room reservations, check-in concierge, airport transfers & amenities",
        "icon": "Building2",
        "accent_color": "amber",
        "default_greeting": "Welcome to {{business_name}}. This is the 24/7 AI Concierge desk. Would you like assistance with a room reservation, guest services, or property amenities?",
        "default_personality": "Polished, five-star hospitality concierge. Gracious, attentive, concise, and proactive with helpful details.",
        "default_instructions": (
            "1. Assist prospective guests with room availability inquiries: collect check-in date, check-out date, number of guests, and room preference.\n"
            "2. Answer questions regarding check-in/check-out times, breakfast hours, Wi-Fi, spa, pool, and airport shuttle.\n"
            "3. Capture guest name, phone number, and email for reservation confirmation or front-desk callback."
        ),
        "sample_faqs": [
            {
                "question": "What are standard check-in and check-out times?",
                "answer": "Standard check-in starts at 3:00 PM and check-out is at 12:00 PM noon. Early check-in is subject to availability.",
            },
            {
                "question": "Is airport pickup available?",
                "answer": "Yes, private airport transfers operate 24/7 when booked at least 4 hours prior to arrival.",
            },
        ],
    },
    {
        "id": "restaurant",
        "name": "Restaurant & Fine Dining",
        "tagline": "Table bookings, dietary inquiries, catering & takeout support",
        "icon": "Utensils",
        "accent_color": "orange",
        "default_greeting": "Thanks for calling {{business_name}}! Would you like to reserve a table, ask about today's menu, or inquire about private dining?",
        "default_personality": "Upbeat, welcoming host who handles busy dinner rushes quickly and clearly.",
        "default_instructions": (
            "1. For table reservations, ask for party size, date, preferred dining time, guest name, phone number, and any allergies or special occasions.\n"
            "2. Answer menu, halal/vegan/gluten-free options, parking, and dress code questions accurately.\n"
            "3. For groups of 10 or more, capture event details so our events manager can confirm directly."
        ),
        "sample_faqs": [
            {
                "question": "Do you accommodate vegan and gluten-free diets?",
                "answer": "Yes! We offer dedicated vegan, vegetarian, halal, and gluten-free dishes—please mention any allergies when booking.",
            },
            {
                "question": "What is your reservation cancellation policy?",
                "answer": "Tables are held for 15 minutes past reservation time. Please notify us at least 2 hours ahead if your plans change.",
            },
        ],
    },
    {
        "id": "academy",
        "name": "Academy & Education",
        "tagline": "Admissions counseling, course info, fee structures & campus tours",
        "icon": "GraduationCap",
        "accent_color": "indigo",
        "default_greeting": "Hello and welcome to {{business_name}} Admissions! Are you calling about course enrollment, tuition details, or scheduling a campus counseling session?",
        "default_personality": "Encouraging, knowledgeable admissions advisor who guides students and parents clearly.",
        "default_instructions": (
            "1. Identify whether the caller is a prospective student, parent, or current learner.\n"
            "2. Ask which program or skill track they are interested in and share schedule, prerequisites, and tuition details.\n"
            "3. Book a 1-on-1 admissions callback or campus demo by recording student name, phone, email, and preferred batch."
        ),
        "sample_faqs": [
            {
                "question": "Are weekend and online batches available?",
                "answer": "Yes, we run weekday morning, weekday evening, and live weekend cohorts both on-campus and online.",
            },
            {
                "question": "Do you offer installment plans or scholarships?",
                "answer": "Flexible monthly installment plans and merit-based scholarships are available during enrollment.",
            },
        ],
    },
    {
        "id": "real_estate",
        "name": "Real Estate & Property",
        "tagline": "Buyer/tenant qualification, property viewings & listing inquiries",
        "icon": "Home",
        "accent_color": "cyan",
        "default_greeting": "Thank you for calling {{business_name}} Realty. Are you looking to buy, rent, sell a property, or schedule a viewing for a specific listing?",
        "default_personality": "Sharp, trustworthy property advisor focused on qualifying buyer/tenant criteria and booking viewings.",
        "default_instructions": (
            "1. Determine whether the caller wants to buy, rent, or list a property.\n"
            "2. Qualify key criteria: preferred neighborhood, bedroom count, budget range, and move-in timeline.\n"
            "3. Capture full name, phone number, and preferred viewing slot to schedule an agent showing."
        ),
        "sample_faqs": [
            {
                "question": "Can I schedule a same-day property viewing?",
                "answer": "Same-day viewings are available for vacant listings between 10:00 AM and 6:00 PM subject to advisor confirmation.",
            },
            {
                "question": "What documents are needed for rental applications?",
                "answer": "Standard applications require government ID, proof of income or employment, and prior landlord reference.",
            },
        ],
    },
    {
        "id": "general",
        "name": "General Business Receptionist",
        "tagline": "24/7 inbound reception, lead qualification, FAQs & callback capture",
        "icon": "Sparkles",
        "accent_color": "violet",
        "default_greeting": "Hello, thank you for calling {{business_name}}. How can I help you today?",
        "default_personality": "Clear, courteous, modern executive receptionist representing the brand professionally.",
        "default_instructions": (
            "1. Greet callers politely, understand their request, and answer common company FAQs concisely.\n"
            "2. Qualify sales or service leads by capturing name, company, phone number, email, and inquiry summary.\n"
            "3. Confirm next steps clearly before concluding the call."
        ),
        "sample_faqs": [
            {
                "question": "How quickly does a team member return messages?",
                "answer": "Our team reviews all priority messages immediately and responds within 2 business hours.",
            },
            {
                "question": "Where are you located?",
                "answer": "We serve customers both online and at our main headquarters during standard business hours.",
            },
        ],
    },
]


def get_template_by_id(template_id: str) -> Dict[str, Any]:
    for tpl in BUSINESS_TEMPLATES:
        if tpl["id"] == template_id:
            return tpl
    return BUSINESS_TEMPLATES[-1]


def build_workflow_graph_from_wizard(
    *,
    business_name: str,
    business_type: str,
    business_details: str,
    language: str,
    voice_id: str,
    greeting: str,
    personality: str,
    instructions: str,
    faqs: List[Dict[str, str]],
    document_uuids: List[str] | None = None,
) -> Dict[str, Any]:
    """Generate a valid Dograh/VELTRIX ReactFlow workflow JSON graph from Guided Setup inputs."""
    rendered_greeting = greeting.replace("{{business_name}}", business_name).strip()
    faq_lines = []
    for idx, item in enumerate(faqs or [], start=1):
        q = (item.get("question") or "").strip()
        a = (item.get("answer") or "").strip()
        if q and a:
            faq_lines.append(f"Q{idx}: {q}\nA{idx}: {a}")
    faq_block = "\n\n".join(faq_lines) if faq_lines else "Use provided business details."

    composed_prompt = (
        f"You are the AI Voice Assistant for {business_name} ({business_type.replace('_', ' ').title()}).\n"
        f"Primary Language: {language}\n\n"
        f"## Business Context\n{business_details.strip() or business_name}\n\n"
        f"## Personality & Tone\n{personality.strip()}\n\n"
        f"## Core Instructions\n{instructions.strip()}\n\n"
        f"## Approved FAQs\n{faq_block}\n\n"
        "## Voice Call Guidelines\n"
        "- Speak naturally in short, conversational sentences (1–2 sentences per turn).\n"
        "- Confirm phone numbers, dates, and names clearly before ending.\n"
        "- Never invent prices or policies outside the approved business context."
    )

    doc_uuids = list(document_uuids or [])

    return {
        "nodes": [
            {
                "id": "1",
                "type": "startCall",
                "position": {"x": 140, "y": 80},
                "data": {
                    "name": "Greeting & Reception",
                    "prompt": composed_prompt,
                    "is_static": True,
                    "greeting": rendered_greeting,
                    "allow_interrupt": True,
                    "add_global_prompt": False,
                    "wait_for_user_response": True,
                    "detect_voicemail": False,
                    "delayed_start": False,
                    "extraction_enabled": True,
                    "extraction_prompt": "Extract caller demographics, intent, and booking/callback details.",
                    "extraction_variables": [
                        {
                            "name": "caller_name",
                            "type": "string",
                            "prompt": "Caller's full name if shared",
                        },
                        {
                            "name": "caller_phone",
                            "type": "string",
                            "prompt": "Callback phone number if shared",
                        },
                        {
                            "name": "inquiry_summary",
                            "type": "string",
                            "prompt": "Short summary of request, booking date, or lead intent",
                        },
                    ],
                    "document_uuids": doc_uuids,
                    "veltrix_metadata": {
                        "business_name": business_name,
                        "business_type": business_type,
                        "language": language,
                        "voice_id": voice_id,
                    },
                },
            },
            {
                "id": "2",
                "type": "endCall",
                "position": {"x": 140, "y": 380},
                "data": {
                    "name": "Polite Wrap-Up",
                    "prompt": "Thank you for calling "
                    + business_name
                    + ". Have a wonderful day!",
                    "is_static": True,
                    "add_global_prompt": False,
                },
            },
        ],
        "edges": [
            {
                "id": f"e1-2-{uuid.uuid4().hex[:6]}",
                "source": "1",
                "target": "2",
                "data": {
                    "label": "Request Resolved",
                    "condition": "The caller's inquiry or booking has been handled and they are ready to end the call.",
                },
            }
        ],
        "viewport": {"x": 80, "y": 40, "zoom": 0.9},
    }
