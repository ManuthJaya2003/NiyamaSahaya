"""HTTP routes for the worker app and officer desk."""

import json
import logging
import math
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from google import genai
from google.genai import errors, types

from app.agents.gemini_client import gemini_generate, gemini_json
from app.agents.payslip_extractor import ALL_FIELDS, NUMERIC_FIELDS, extract_payslip
from app.agents.triage import run_triage
from app.agents.voice_fallback import VoiceClipError, facts_from_clip
from app.config import get_settings
from app.engine.answers import (
    RECORD_ANSWER_DECLARATION,
    AnswerError,
    next_question,
    record_answer,
)
from app.engine.loader import RULES_DIR, load_pack
from app.privacy import mask_value
from app.schemas.case import AuditEntry, Case, Evidence, OfficerAction
from app.schemas.rule import Question
from app.schemas.session import (
    AnswerIn,
    CasePatch,
    DocumentExtraction,
    ExtractedField,
    LiveTokenIn,
    LiveTokenOut,
    SessionCreate,
    SessionOut,
    SessionSubmit,
    SubmitOut,
    VoiceClipOut,
)
from app.store.sqlite import SQLiteStore

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
store = SQLiteStore()
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/mp3",
}
PACK_NAME = re.compile(r"^[a-z0-9_-]+$")
RULES_FOR_ISSUE = {
    "unpaid_overtime": {"overtime"},
    "unpaid_epf_etf": {"epf_employer", "epf_employee", "etf_employer"},
}
INTAKE_QUESTIONS = {
    "unpaid_overtime": [
        Question(
            fact="sector",
            en="What type of workplace do you work in?",
            si="ඔබ සේවය කරන්නේ කුමන ආකාරයේ සේවා ස්ථානයකද?",
            ta="நீங்கள் எந்த வகையான பணியிடத்தில் வேலை செய்கிறீர்கள்?",
        ),
        Question(
            fact="weekly_hours",
            en="How many hours do you work in a normal week?",
            si="සාමාන්‍ය සතියක ඔබ පැය කීයක් වැඩ කරනවාද?",
            ta="ஒரு வழக்கமான வாரத்தில் எத்தனை மணிநேரம் வேலை செய்கிறீர்கள்?",
        ),
        Question(
            fact="overtime_hours_month",
            en="How many overtime hours have not been paid this month?",
            si="මෙම මාසයේ නොගෙවූ අතිකාල පැය ගණන කීයද?",
            ta="இந்த மாதம் செலுத்தப்படாத மேலதிக நேர மணிநேரம் எத்தனை?",
        ),
    ],
    "unpaid_epf_etf": [
        Question(
            fact="epf_paid_by_employer",
            en="Has your employer paid your EPF contributions?",
            si="ඔබගේ සේවායෝජකයා EPF දායක මුදල් ගෙවා තිබේද?",
            ta="உங்கள் பணியமர்த்துநர் EPF பங்களிப்புகளைச் செலுத்தியுள்ளாரா?",
        ),
        Question(
            fact="etf_paid_by_employer",
            en="Has your employer paid your ETF contributions?",
            si="ඔබගේ සේවායෝජකයා ETF දායක මුදල් ගෙවා තිබේද?",
            ta="உங்கள் பணியமர்த்துநர் ETF பங்களிப்புகளைச் செலுத்தியுள்ளாரா?",
        ),
        Question(
            fact="months_unpaid",
            en="For how many months have contributions been unpaid?",
            si="දායක මුදල් නොගෙවා ඇති මාස ගණන කීයද?",
            ta="எத்தனை மாதங்களாக பங்களிப்புகள் செலுத்தப்படவில்லை?",
        ),
    ],
    "wrongful_termination": [
        Question(
            fact="issue_summary",
            en="Briefly describe what happened with your employment.",
            si="ඔබගේ රැකියාව සම්බන්ධයෙන් සිදු වූ දේ කෙටියෙන් විස්තර කරන්න.",
            ta="உங்கள் வேலை தொடர்பாக என்ன நடந்தது என்பதைச் சுருக்கமாக விவரிக்கவும்.",
        ),
    ],
    "unknown": [
        Question(
            fact="issue_summary",
            en="Briefly describe the workplace issue you need help with.",
            si="ඔබට සහාය අවශ්‍ය සේවා ස්ථානයේ ගැටලුව කෙටියෙන් විස්තර කරන්න.",
            ta="உங்களுக்கு உதவி தேவைப்படும் பணியிடப் பிரச்சினையைச் சுருக்கமாக விவரிக்கவும்.",
        ),
    ],
}


def _session_or_404(session_id: str) -> dict[str, Any]:
    session = store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["submitted"]:
        raise HTTPException(status_code=409, detail="Session has already been submitted")
    return session


def _approved_rules(pack: str):
    if not PACK_NAME.fullmatch(pack):
        raise HTTPException(status_code=404, detail="Rule pack not found")
    pack_dir = RULES_DIR / "packs" / pack
    draft_path = RULES_DIR / "drafts" / f"{pack}.json"
    if not pack_dir.is_dir() and not draft_path.is_file():
        raise HTTPException(status_code=404, detail="Rule pack not found")
    return load_pack(pack, RULES_DIR)


def _next_question(session: dict[str, Any]):
    relevant_calculations = RULES_FOR_ISSUE.get(session["issue_type"], set())
    rules = [
        rule
        for rule in _approved_rules("labour")
        if rule.calculation.type in relevant_calculations
    ]
    return next_question(
        session["facts"],
        rules,
        INTAKE_QUESTIONS.get(session["issue_type"], []),
    )


def _parse_corrections(raw: str) -> dict[str, float | int | str | None]:
    try:
        values = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Corrections must be valid JSON") from exc
    if not isinstance(values, dict) or not values:
        raise HTTPException(status_code=422, detail="Provide at least one corrected field")

    invalid = set(values) - set(ALL_FIELDS)
    if invalid:
        raise HTTPException(status_code=422, detail="One or more fields cannot be corrected")

    corrections: dict[str, float | int | str | None] = {}
    for name, value in values.items():
        if value is None or value == "":
            corrections[name] = None
        elif name in NUMERIC_FIELDS:
            if isinstance(value, bool):
                raise HTTPException(status_code=422, detail=f"{name} must be a non-negative number")
            try:
                number = float(str(value).replace(",", "").strip())
            except ValueError as exc:
                raise HTTPException(
                    status_code=422, detail=f"{name} must be a non-negative number"
                ) from exc
            if not math.isfinite(number) or number < 0:
                raise HTTPException(status_code=422, detail=f"{name} cannot be negative")
            corrections[name] = number
        else:
            if not isinstance(value, str) or len(value) > 40:
                raise HTTPException(status_code=422, detail=f"{name} is invalid")
            corrections[name] = value.strip()
    return corrections


@router.get("/rules/{pack}")
def get_rules(pack: str) -> dict[str, Any]:
    rules = _approved_rules(pack)
    return {"pack": pack, "rules": [rule.model_dump(mode="json") for rule in rules]}


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate) -> SessionOut:
    session_id = str(uuid4())
    session = store.create_session(session_id, payload.language, payload.issue_type)
    return SessionOut(
        session_id=session_id,
        language=payload.language,
        issue_type=payload.issue_type,
        next_question=_next_question(session),
    )


@router.post("/sessions/{session_id}/answers")
def answer_session(session_id: str, payload: AnswerIn) -> dict[str, Any]:
    session = _session_or_404(session_id)
    if payload.fact == "claimed_amount" and payload.value in (None, ""):
        facts = {fact: value for fact, value in session["facts"].items() if fact != "claimed_amount"}
    else:
        try:
            facts = record_answer(session["facts"], payload.fact, payload.value)
        except AnswerError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    current_question = _next_question(session)
    optional_facts = {"claimed_amount"}
    is_correction = payload.fact in session["facts"] and payload.fact not in optional_facts
    accepted = is_correction or (
        payload.fact in optional_facts
        if current_question.done
        else payload.fact == current_question.fact
    )
    if not accepted:
        raise HTTPException(
            status_code=409,
            detail=(
                "Only optional claim details can be added after the intake is complete"
                if current_question.done
                else f"Answer the current question first: {current_question.fact}"
            ),
        )
    session["facts"] = facts
    store.update_session(session)
    question = _next_question(session)
    return {"facts": session["facts"], "next_question": question.model_dump(mode="json")}


@router.post("/sessions/{session_id}/documents", response_model=DocumentExtraction)
async def upload_document(
    session_id: str,
    file: Annotated[UploadFile | None, File()] = None,
    corrections: Annotated[str | None, Form()] = None,
) -> DocumentExtraction:
    session = _session_or_404(session_id)
    if file is not None:
        if file.content_type not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP payslip image")
        image = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(image) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Payslip image must be 8 MB or smaller")
        if not image:
            raise HTTPException(status_code=422, detail="The uploaded image is empty")
        if not get_settings().gemini_api_key:
            raise HTTPException(
                status_code=503,
                detail="Payslip extraction is unavailable until the server is configured",
            )
        try:
            extraction = extract_payslip(image, file.content_type, gemini_generate())
        except errors.APIError as exc:
            raise HTTPException(
                status_code=502, detail="Payslip extraction failed; retry or enter fields manually"
            ) from exc
        session["evidence"] = [
            item for item in session["evidence"] if item.get("type") != "payslip"
        ]
        session["evidence"].append(
            Evidence(
                type="payslip",
                fields={field.name: field.value for field in extraction.fields},
                confirmed_by_user=False,
            ).model_dump(mode="json")
        )
        store.update_session(session)
        return extraction

    if corrections is None:
        raise HTTPException(status_code=422, detail="Upload an image or confirm corrected fields")
    updates = _parse_corrections(corrections)
    evidence = next(
        (item for item in session["evidence"] if item.get("type") == "payslip"), None
    )
    existing_fields = evidence["fields"] if evidence else {}
    fields = {**existing_fields, **updates}
    confirmed = Evidence(type="payslip", fields=fields, confirmed_by_user=True)
    session["evidence"] = [
        item for item in session["evidence"] if item.get("type") != "payslip"
    ]
    session["evidence"].append(confirmed.model_dump(mode="json"))
    store.update_session(session)
    return DocumentExtraction(
        document_type="payslip",
        fields=[
            ExtractedField(
                name=name,
                value=fields.get(name),
                confidence=1.0 if name in updates else 0.0,
                needs_review=name not in updates,
            )
            for name in ALL_FIELDS
        ],
    )


@router.post("/sessions/{session_id}/submit", response_model=SubmitOut)
def submit_session(session_id: str, payload: SessionSubmit) -> SubmitOut:
    session = _session_or_404(session_id)
    if payload.issue_type != session["issue_type"]:
        raise HTTPException(status_code=409, detail="Issue type does not match this session")
    question = _next_question(session)
    if not question.done:
        raise HTTPException(
            status_code=409,
            detail=f"Answer the next question before submitting: {question.fact}",
        )
    rules = [
        rule
        for rule in _approved_rules("labour")
        if rule.calculation.type in RULES_FOR_ISSUE.get(session["issue_type"], set())
    ]
    settings = get_settings()
    generate_text = gemini_json() if settings.gemini_api_key else None
    result = run_triage(
        case_id=str(uuid4()),
        language=session["language"],
        facts=session["facts"],
        evidence=[Evidence.model_validate(item) for item in session["evidence"]],
        rules=rules,
        issue_type=session["issue_type"],
        generate_text=generate_text,
    )
    store.save_case(result.case)
    session["submitted"] = True
    store.update_session(session)
    return SubmitOut(case=result.case)


@router.post("/sessions/{session_id}/voice", response_model=VoiceClipOut)
async def transcribe_voice_clip(
    session_id: str,
    file: Annotated[UploadFile, File()],
) -> VoiceClipOut:
    """Fallback when the live conversation is unavailable: one clip, sent to Flash.

    Returns the transcript and the whitelisted facts heard in it. The client
    still posts each fact to /answers, so ordering and validation are unchanged.
    """
    session = _session_or_404(session_id)
    mime_type = (file.content_type or "").split(";")[0].strip().lower()
    if mime_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=415, detail="Upload a WebM, OGG, WAV, MP3 or MP4 recording")
    audio = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(audio) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Recording must be 8 MB or smaller")
    if not audio:
        raise HTTPException(status_code=422, detail="The uploaded recording is empty")
    if not get_settings().gemini_api_key:
        raise HTTPException(
            status_code=503,
            detail="Voice transcription is unavailable until the server is configured",
        )
    try:
        clip = facts_from_clip(audio, mime_type, session["language"], gemini_generate())
    except VoiceClipError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except errors.APIError as exc:
        logger.warning("Voice clip transcription failed with HTTP status %s", exc.code)
        raise HTTPException(
            status_code=502, detail="The recording could not be transcribed; retry or type the answer"
        ) from exc
    return VoiceClipOut(transcript=clip["transcript"], facts=clip["facts"])


@router.get("/cases", response_model=list[Case])
def list_cases() -> list[Case]:
    # Defence in depth: mask again on the way out, even though free text is masked on input.
    return [
        Case.model_validate(mask_value(case.model_dump(mode="json")))
        for case in store.list_cases()
    ]


@router.patch("/cases/{case_id}", response_model=Case)
def update_case(case_id: str, payload: CasePatch) -> Case:
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if payload.action == "accept" and case.status == "accepted":
        raise HTTPException(status_code=409, detail="Case is already accepted")
    if payload.action == "request_documents" and case.status == "documents_requested":
        raise HTTPException(status_code=409, detail="Documents have already been requested")
    if payload.action == "reroute" and payload.new_desk is None:
        raise HTTPException(status_code=422, detail="A destination desk is required to reroute")
    if payload.action == "reroute" and payload.new_desk == case.desk:
        raise HTTPException(status_code=409, detail="Case is already assigned to this desk")
    if payload.action == "override" and payload.new_priority_score is None:
        raise HTTPException(status_code=422, detail="A priority score is required to override")
    if payload.action == "override" and payload.new_priority_score == case.priority.score:
        raise HTTPException(status_code=409, detail="Priority score is already set to this value")

    action: OfficerAction = payload
    case.audit.append(AuditEntry(**action.model_dump(), created_at=datetime.now(UTC)))
    if action.action == "accept":
        case.status = "accepted"
    elif action.action == "request_documents":
        case.status = "documents_requested"
    elif action.action == "reroute":
        case.status = "rerouted"
        case.desk = action.new_desk
    elif action.action == "override":
        case.status = "overridden"
        case.priority.score = action.new_priority_score
    store.save_case(case)
    return case


@router.post("/live-token", response_model=LiveTokenOut)
def create_live_token(payload: LiveTokenIn) -> LiveTokenOut:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Live voice is not configured on the server")
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=30)
    language_name = {"en": "English", "si": "Sinhala", "ta": "Tamil"}[payload.language]
    system_instruction = (
        f"You are a careful assistant helping a Sri Lankan worker prepare a labour complaint. "
        f"Speak in {language_name}. Ask one short question at a time. Never ask for a name, "
        "NIC number, phone number, or address. Do not decide legal outcomes or calculate "
        "entitlements. Use record_answer only for a whitelisted fact the worker explicitly "
        "stated; never guess. Explain that an officer reviews the case."
    )
    live_config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=system_instruction,
        session_resumption=types.SessionResumptionConfig(),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        tools=[
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(**RECORD_ANSWER_DECLARATION)
                ]
            )
        ],
    )
    client = genai.Client(api_key=settings.gemini_api_key, http_options={"api_version": "v1beta"})
    try:
        token = client.auth_tokens.create(
            config=types.CreateAuthTokenConfig(
                uses=1,
                expire_time=expires_at,
                new_session_expire_time=now + timedelta(minutes=1),
                live_connect_constraints=types.LiveConnectConstraints(
                    model=settings.model_live,
                    config=live_config,
                ),
            )
        )
    except errors.APIError as exc:
        logger.warning(
            "Gemini Live token request failed with HTTP status %s",
            exc.code,
        )
        if exc.code in {401, 403}:
            detail = (
                "Gemini rejected the server API key or project access. Check that the key "
                "is valid and that the project can use the Gemini Live API."
            )
        elif exc.code == 400:
            detail = (
                "Gemini rejected the Live API model or token configuration. Check MODEL_LIVE "
                "and the Live API settings."
            )
        elif exc.code == 429:
            detail = "Gemini Live API quota was exceeded. Check the project's quota and billing."
        else:
            detail = f"Gemini Live token request failed with HTTP status {exc.code}."
        raise HTTPException(status_code=502, detail=detail) from exc
    if not token.name:
        raise HTTPException(status_code=502, detail="Live API returned an incomplete token")
    return LiveTokenOut(
        token=token.name,
        expires_at=expires_at.isoformat().replace("+00:00", "Z"),
        model=settings.model_live,
    )
