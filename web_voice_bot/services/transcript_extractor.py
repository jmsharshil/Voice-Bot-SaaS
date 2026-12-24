import json
import logging
import re
import threading
import time
from typing import Optional

from django.conf import settings
from django.db import OperationalError, close_old_connections
from openai import AzureOpenAI

from web_voice_bot.models import WebVoiceSession, WebVoiceSessionInsight, WellnessMember

logger = logging.getLogger(__name__)

_EXTRACTION_LOCK = threading.Lock()
_IN_FLIGHT_SESSIONS: set[str] = set()

_EXTRACTION_PROMPT = """You are an AI intake data extraction specialist for the AIA-NY Senior Wellness Program.
Analyze the conversation transcript between the User (senior participant) and the Assistant (AI voice agent).

Extract the following details accurately. If a field was not mentioned or is unclear, return an empty string "".
Return ONLY a valid JSON object with these exact keys:
{
  "user_name": "Full name of the participant",
  "address": "Full street address, city, state, zip",
  "phone": "Participant phone number",
  "dob": "Date of birth (prefer YYYY-MM-DD if complete, otherwise as stated)",
  "email": "Email address",
  "emergency_contact_name": "Emergency contact person's full name",
  "emergency_relationship": "Relationship to participant (e.g. Spouse, Son, Daughter, Friend)",
  "emergency_phone": "Emergency contact phone number",
  "pcp_name": "Primary Care Physician (PCP) name",
  "pcp_contact_info": "Primary Care Physician clinic/hospital/phone/contact details",
  "outcome": "One of: Completed | Partial | Follow-up Needed | No Conversation",
  "summary": "Concise 1-3 sentence summary of the conversation and what was collected or still missing"
}"""


def _get_openai_client() -> AzureOpenAI:
    api_key = getattr(settings, "AZURE_OPENAI_API_KEY", None)
    endpoint = getattr(settings, "AZURE_OPENAI_ENDPOINT", None)
    api_version = getattr(settings, "AZURE_OPENAI_API_VERSION", None) or "2024-08-01-preview"
    if not api_key or not endpoint:
        raise ValueError("AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT must be configured.")
    return AzureOpenAI(
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
    )


def _clean_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() in ("null", "none", "n/a", "unknown") else s


def _link_member_if_missing(session: WebVoiceSession, phone: str, user_name: str) -> None:
    if session.member_id:
        return
    member = None
    if phone:
        member = WellnessMember.objects.filter(phone=phone).first()
        if not member:
            digits = re.sub(r"\D", "", phone)
            if digits:
                for cand in WellnessMember.objects.all():
                    if re.sub(r"\D", "", cand.phone) == digits:
                        member = cand
                        break
    if not member and user_name:
        member = WellnessMember.objects.filter(name__iexact=user_name).first()
    if member:
        session.member = member
        session.save(update_fields=["member"])


def extract_session_insight(session_id: str) -> Optional[WebVoiceSessionInsight]:
    """
    Runs Azure OpenAI structured extraction on a WebVoiceSession's transcript
    and saves/updates WebVoiceSessionInsight.
    """
    session = WebVoiceSession.objects.prefetch_related("messages").filter(session_id=session_id).first()
    if not session:
        return None

    messages = list(session.messages.all())
    if not messages:
        insight, _ = WebVoiceSessionInsight.objects.update_or_create(
            session=session,
            defaults={
                "outcome": "No Conversation",
                "summary": "No transcript messages were recorded for this session.",
                "raw_extraction": {},
            },
        )
        return insight

    transcript_text = "\n".join(
        f"{'User' if m.role == 'user' else 'Assistant'}: {m.text}"
        for m in messages
    )

    client = _get_openai_client()
    deployment = getattr(settings, "AZURE_OPENAI_DEPLOYMENT", None) or "gpt-4o-mini"

    response = client.chat.completions.create(
        model=deployment,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": _EXTRACTION_PROMPT},
            {"role": "user", "content": f"Transcript:\n{transcript_text}"},
        ],
    )

    raw_content = (response.choices[0].message.content or "{}").strip()
    parsed = json.loads(raw_content)

    user_name = _clean_str(parsed.get("user_name"))
    phone = _clean_str(parsed.get("phone"))

    # Fallback to linked WellnessMember if phone/name wasn't repeated in transcript
    if session.member:
        if not user_name:
            user_name = session.member.name
        if not phone:
            phone = session.member.phone

    defaults = {
        "user_name": user_name[:150],
        "address": _clean_str(parsed.get("address")),
        "phone": phone[:50],
        "dob": _clean_str(parsed.get("dob"))[:50],
        "email": _clean_str(parsed.get("email"))[:150],
        "emergency_contact_name": _clean_str(parsed.get("emergency_contact_name"))[:150],
        "emergency_relationship": _clean_str(parsed.get("emergency_relationship"))[:80],
        "emergency_phone": _clean_str(parsed.get("emergency_phone"))[:50],
        "pcp_name": _clean_str(parsed.get("pcp_name"))[:150],
        "pcp_contact_info": _clean_str(parsed.get("pcp_contact_info")),
        "outcome": _clean_str(parsed.get("outcome"))[:100] or "Completed",
        "summary": _clean_str(parsed.get("summary")),
        "raw_extraction": parsed,
    }

    insight = None
    for attempt in range(5):
        try:
            _link_member_if_missing(session, phone, user_name)
            insight, _ = WebVoiceSessionInsight.objects.update_or_create(
                session=session,
                defaults=defaults,
            )
            break
        except OperationalError as exc:
            if "database is locked" in str(exc).lower() and attempt < 4:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise
    return insight


def extract_session_insight_in_background(session_id: str) -> None:
    """Fires AI transcript extraction in a non-blocking daemon thread (deduplicated per session)."""
    sid = str(session_id)
    with _EXTRACTION_LOCK:
        if sid in _IN_FLIGHT_SESSIONS:
            return
        _IN_FLIGHT_SESSIONS.add(sid)

    def _worker():
        try:
            time.sleep(0.3)
            for attempt in range(4):
                try:
                    close_old_connections()
                    extract_session_insight(sid)
                    break
                except OperationalError as exc:
                    if "locked" in str(exc).lower() and attempt < 3:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    raise
        except Exception:
            logger.exception("Background transcript extraction failed for session %s", sid)
        finally:
            with _EXTRACTION_LOCK:
                _IN_FLIGHT_SESSIONS.discard(sid)
            close_old_connections()

    threading.Thread(target=_worker, daemon=True).start()
