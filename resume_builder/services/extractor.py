"""
LLM-based Resume Data Extractor
===============================
Extracts structured candidate resume JSON from a Sarvam call transcript
and call record metadata using Azure OpenAI.
"""

import json
import logging
from django.conf import settings
from openai import AzureOpenAI

logger = logging.getLogger(__name__)

_EXTRACTION_SYSTEM_PROMPT = """You are an expert HR & Resume Structuring Assistant.
Given a phone call transcript between an AI voice agent and a candidate, extract all resume details provided by the candidate into a clean JSON object.

Return ONLY valid JSON with this exact schema:
{
  "has_sufficient_data": true,
  "full_name": "",
  "headline": "",
  "email": "",
  "phone": "",
  "location": "",
  "linkedin": "",
  "portfolio": "",
  "summary": "",
  "experience": [
    {
      "role": "",
      "company": "",
      "duration": "",
      "location": "",
      "highlights": [""]
    }
  ],
  "education": [
    {
      "degree": "",
      "institution": "",
      "year": "",
      "grade": ""
    }
  ],
  "skills": [""],
  "projects": [
    {
      "name": "",
      "description": "",
      "technologies": ""
    }
  ],
  "certifications": [""],
  "languages": [""]
}

Rules:
- Set "has_sufficient_data" to false ONLY if the candidate did not share meaningful resume details (e.g. hung up immediately, wrong number, or refused).
- Write a crisp, professional 2-3 sentence "summary" in third-person/resume style based on what the candidate shared, if they didn't dictate one verbatim.
- Clean up spoken numbers/emails (e.g., "at gmail dot com" -> "@gmail.com") and capitalize proper nouns.
- Omit empty placeholder items from arrays (do not include empty strings or empty objects).
- Never invent experience, degrees, or companies not mentioned in the transcript.
"""


def _get_azure_client() -> AzureOpenAI:
    return AzureOpenAI(
        api_key=settings.AZURE_OPENAI_API_KEY,
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_version=settings.AZURE_OPENAI_API_VERSION,
    )


def _clean_list_of_strings(items) -> list:
    if not isinstance(items, list):
        return []
    return [str(x).strip() for x in items if x and str(x).strip()]


def _clean_list_of_dicts(items, required_keys) -> list:
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if any(item.get(k) and str(item.get(k)).strip() for k in required_keys):
            cleaned.append(item)
    return cleaned


def extract_resume_data(transcript: str, call_record=None, cdr_payload: dict = None) -> dict:
    """
    Calls Azure OpenAI to extract structured resume fields from a transcript
    and/or structured Sarvam CDR payload fields.
    Enriches missing name/phone from call_record metadata when available.
    """
    client = _get_azure_client()

    context_hints = []
    if call_record:
        if getattr(call_record, "candidate_name", ""):
            cname = str(call_record.candidate_name).strip()
            if cname.lower() not in {"customer", "candidate", "unknown", "unknown candidate", ""}:
                context_hints.append(f"Caller Name (metadata): {cname}")
        if getattr(call_record, "phone_number", ""):
            context_hints.append(f"Caller Phone (metadata): {call_record.phone_number}")
        if isinstance(getattr(call_record, "summary", None), dict) and call_record.summary:
            context_hints.append(f"Call Summary Metadata: {json.dumps(call_record.summary, ensure_ascii=False)}")

    if isinstance(cdr_payload, dict) and cdr_payload:
        cdr_resume_keys = (
            "candidate_name", "preferred_language", "mobile_number", "email_address",
            "current_city", "education_details", "work_experience_details",
            "skills", "resume_completed", "call_summary",
        )
        cdr_subset = {
            k: cdr_payload.get(k)
            for k in cdr_resume_keys
            if cdr_payload.get(k) not in (None, "", [])
        }
        if cdr_subset:
            context_hints.append(f"Sarvam CDR Resume Fields: {json.dumps(cdr_subset, ensure_ascii=False)}")

    user_prompt = ""
    if context_hints:
        user_prompt += "METADATA & SARVAM CDR FIELDS:\n" + "\n".join(context_hints) + "\n\n"
    if transcript and str(transcript).strip():
        user_prompt += f"CALL TRANSCRIPT:\n{transcript}"
    else:
        user_prompt += "CALL TRANSCRIPT:\n(Not provided; use the Sarvam CDR Resume Fields above.)"

    response = client.chat.completions.create(
        model=settings.AZURE_OPENAI_DEPLOYMENT,
        messages=[
            {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=1800,
        response_format={"type": "json_object"},
    )

    try:
        from conversations.services.token_tracker import log_ai_tokens
        usage = getattr(response, "usage", None)
        if usage:
            agent_name = call_record.sarvam_agent.name if (call_record and call_record.sarvam_agent) else ""
            log_ai_tokens(
                feature="Resume Extraction",
                model_name=settings.AZURE_OPENAI_DEPLOYMENT or "gpt-4.1-mini",
                agent_name=agent_name,
                prompt_tokens=getattr(usage, "prompt_tokens", 0),
                completion_tokens=getattr(usage, "completion_tokens", 0),
                total_tokens=getattr(usage, "total_tokens", 0),
            )
    except Exception:
        pass

    raw_content = response.choices[0].message.content or "{}"
    data = json.loads(raw_content)

    # Normalize fields (fallback to CDR payload / call_record metadata)
    cdr = cdr_payload if isinstance(cdr_payload, dict) else {}

    phone = str(data.get("phone") or cdr.get("mobile_number") or "").strip()
    if not phone and call_record and getattr(call_record, "phone_number", ""):
        phone = str(call_record.phone_number).strip()

    email = str(data.get("email") or cdr.get("email_address") or "").strip()
    location = str(data.get("location") or cdr.get("current_city") or "").strip()

    full_name = str(data.get("full_name") or cdr.get("candidate_name") or "").strip()
    if not full_name and call_record and getattr(call_record, "candidate_name", ""):
        cand = str(call_record.candidate_name).strip()
        if cand.lower() not in {"customer", "candidate", "unknown", "unknown candidate", ""}:
            full_name = cand

    normalized = {
        "has_sufficient_data": bool(data.get("has_sufficient_data", False)),
        "full_name": full_name,
        "headline": str(data.get("headline") or "").strip(),
        "email": email,
        "phone": phone,
        "location": location,
        "linkedin": str(data.get("linkedin") or "").strip(),
        "portfolio": str(data.get("portfolio") or "").strip(),
        "summary": str(data.get("summary") or "").strip(),
        "experience": _clean_list_of_dicts(data.get("experience"), ["role", "company"]),
        "education": _clean_list_of_dicts(data.get("education"), ["degree", "institution"]),
        "skills": _clean_list_of_strings(data.get("skills")),
        "projects": _clean_list_of_dicts(data.get("projects"), ["name", "description"]),
        "certifications": _clean_list_of_strings(data.get("certifications")),
        "languages": _clean_list_of_strings(data.get("languages")),
    }
    return normalized
