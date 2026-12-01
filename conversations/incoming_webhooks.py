import csv
import io
import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view
from rest_framework.response import Response

from conversations.models import KylasWebhookLeadAudit, SarvamAgent, SarvamCallRecord
from conversations.services.kylas_city_router import extract_target_center, resolve_agent_by_city
from conversations.services.kylas_sarvam_bridge import (
    KylasService,
    SarvamAgentService,
    normalize_phone_e164,
)

logger = logging.getLogger(__name__)
IST_TZ = ZoneInfo("Asia/Kolkata")


def _extract_lead_fields(raw_data):
    """
    Smart Parser: Handles flat JSON payloads as well as deeply nested CRM payloads
    (e.g., Kylas CRM lead events: entity.phoneNumbers, entity.firstName, entity.city, entity.campaign).
    Normalizes phone numbers cleanly into E.164 format and returns rich audit metadata.
    """
    entity = raw_data.get("entity") if isinstance(raw_data.get("entity"), dict) else raw_data
    if not isinstance(entity, dict):
        entity = raw_data

    # 1. Extract & Normalize Phone Number (checking primary phone first, then any fallback phone entry)
    raw_phone_display = ""
    normalized_phone = None
    phone_error = None

    phone_numbers_list = entity.get("phoneNumbers") or entity.get("phone_numbers") or raw_data.get("phoneNumbers")
    if isinstance(phone_numbers_list, list) and len(phone_numbers_list) > 0:
        # Sort so primary=True comes first, then try every entry until a valid phone is found
        ordered_phones = sorted(
            [p for p in phone_numbers_list if isinstance(p, dict)],
            key=lambda p: 0 if p.get("primary") else 1,
        )
        for p_entry in ordered_phones:
            val = p_entry.get("value") or p_entry.get("number") or p_entry.get("phone")
            dial_code = p_entry.get("dialCode") or p_entry.get("dial_code") or ""
            if val is not None and str(val).strip():
                candidate_raw = f"{dial_code}{val}" if dial_code and not str(val).strip().startswith("+") else str(val).strip()
                if not raw_phone_display:
                    raw_phone_display = candidate_raw
                norm, err = normalize_phone_e164(val, dial_code=dial_code)
                if norm:
                    normalized_phone = norm
                    raw_phone_display = candidate_raw
                    phone_error = None
                    break
                else:
                    phone_error = err

    # Case B: Flat keys fallback
    if not normalized_phone:
        flat_phone = (
            entity.get("phone_number")
            or entity.get("phone")
            or entity.get("mobile")
            or entity.get("contact_number")
            or entity.get("user_phone")
            or entity.get("number")
            or raw_data.get("phone_number")
            or raw_data.get("phone")
            or raw_data.get("mobile")
        )
        if flat_phone is not None and str(flat_phone).strip():
            raw_phone_display = str(flat_phone).strip()
            norm, err = normalize_phone_e164(flat_phone)
            if norm:
                normalized_phone = norm
                phone_error = None
            else:
                phone_error = err

    if not normalized_phone and not phone_error:
        phone_error = "Missing required phone number in webhook payload."

    # 2. Extract Candidate Name (supports firstName + lastName, or single name fields)
    first_name = entity.get("firstName") or entity.get("first_name") or ""
    last_name = entity.get("lastName") or entity.get("last_name") or ""

    full_name_parts = [
        str(p).strip()
        for p in [first_name, last_name]
        if p and str(p).strip() and str(p).lower() != "null"
    ]
    if full_name_parts:
        candidate_name = " ".join(full_name_parts)
    else:
        candidate_name = (
            entity.get("customer_name")
            or entity.get("candidate_name")
            or entity.get("name")
            or entity.get("user_name")
            or entity.get("full_name")
            or raw_data.get("customer_name")
            or raw_data.get("name")
            or "Valued Customer"
        )
    candidate_name = str(candidate_name).strip()

    # 3. Language & Position
    language = (
        entity.get("language")
        or entity.get("langauge")
        or entity.get("lang")
        or entity.get("locale")
        or raw_data.get("language")
        or raw_data.get("langauge")
        or raw_data.get("lang")
        or raw_data.get("locale")
        or "hi-IN"
    )
    applied_position = entity.get("applied_position") or entity.get("position") or "Admission Counselor"

    # 4. Extract Dynamic Extra Prompt Variables for Sarvam Agent (city, campaign, company, etc.)
    extra_vars = {}
    lead_city = str(entity.get("city") or raw_data.get("city") or "").strip()
    if lead_city:
        extra_vars["city"] = lead_city
    if entity.get("state"):
        extra_vars["state"] = str(entity["state"])
    if entity.get("companyName"):
        extra_vars["company_name"] = str(entity["companyName"])

    campaign_name = ""
    campaign_obj = entity.get("campaign")
    if isinstance(campaign_obj, dict) and campaign_obj.get("value"):
        campaign_name = str(campaign_obj["value"]).strip()
        extra_vars["campaign_name"] = campaign_name
    elif isinstance(campaign_obj, str) and campaign_obj.strip():
        campaign_name = campaign_obj.strip()
        extra_vars["campaign_name"] = campaign_name
    elif entity.get("utmCampaign"):
        campaign_name = str(entity["utmCampaign"]).strip()
        extra_vars["campaign_name"] = campaign_name

    if entity.get("utmSource"):
        extra_vars["source"] = str(entity["utmSource"])

    custom_fields = entity.get("customFieldValues") or {}
    if isinstance(custom_fields, dict):
        for k, v in custom_fields.items():
            if v is not None and str(v).strip() != "":
                extra_vars[k] = str(v)

    for source_dict in [raw_data, entity]:
        for k, v in source_dict.items():
            if (
                k
                not in [
                    "entity",
                    "phoneNumbers",
                    "emails",
                    "customFieldValues",
                    "campaign",
                    "ownerId",
                    "createdBy",
                    "updatedBy",
                ]
                and not isinstance(v, (dict, list))
            ):
                if v is not None and str(v).strip() != "" and str(v).lower() not in ["null", "none", "nan"]:
                    extra_vars[k] = str(v)

    # 5. Extract CRM Lead ID (e.g. Kylas entity.id, lead_id, or root id)
    crm_lead_id = (
        entity.get("id")
        or raw_data.get("id")
        or raw_data.get("lead_id")
        or entity.get("lead_id")
        or entity.get("leadId")
        or raw_data.get("leadId")
    )

    meta = {
        "raw_phone": raw_phone_display,
        "phone_error": phone_error,
        "campaign_name": campaign_name,
        "lead_city": lead_city,
        "webhook_event": str(raw_data.get("event") or raw_data.get("event_type") or "CRM Webhook")[:100],
        "webhook_event_id": str(raw_data.get("eventId") or raw_data.get("event_id") or "")[:150],
    }

    return normalized_phone, candidate_name, language, applied_position, extra_vars, crm_lead_id, meta


def _parse_sarvam_trigger_result(sarvam_response):
    """
    Accurately classifies whether SarvamAgentService.trigger_outbound_call succeeded or failed
    (catches 401, 402, 403, 404, 422, 429, 500, 502, 503, 504, network timeouts, or error keys).
    """
    is_success = True
    error_msg = None
    http_status = None
    attempts_used = 1
    interaction_id = None
    sarvam_attempt_id = None

    if not isinstance(sarvam_response, dict):
        return False, f"Unexpected response type: {type(sarvam_response).__name__}", None, 1, None, None

    http_status = sarvam_response.get("_http_status")
    attempts_used = int(sarvam_response.get("_attempts") or 1)
    interaction_id = sarvam_response.get("interaction_id") or sarvam_response.get("id")
    sarvam_attempt_id = sarvam_response.get("attempt_id") or sarvam_response.get("attemptId")

    err_val = sarvam_response.get("error")
    code_val = sarvam_response.get("code")
    code_is_err = False
    try:
        if code_val is not None and int(code_val) >= 400:
            code_is_err = True
    except Exception:
        if code_val:
            code_is_err = True

    http_is_err = http_status is not None and (http_status == 0 or http_status >= 400)

    if err_val or code_is_err or http_is_err:
        is_success = False
        if isinstance(err_val, dict):
            details = (err_val.get("data") or {}).get("details") if isinstance(err_val.get("data"), dict) else ""
            base_msg = err_val.get("message") or str(err_val)
            error_msg = f"{base_msg} ({details})" if details else str(base_msg)
        elif err_val:
            error_msg = str(err_val)
        else:
            error_msg = str(sarvam_response.get("message") or sarvam_response)

    return is_success, error_msg, http_status, attempts_used, interaction_id, sarvam_attempt_id


def retry_kylas_webhook_audit(audit: KylasWebhookLeadAudit):
    """
    Re-attempts triggering an outbound call for an existing FAILED or BLOCKED KylasWebhookLeadAudit entry.
    Uses the stored raw_payload so phone normalization, city routing, and call record linkage stay 100% consistent.
    Returns (success: bool, message: str).
    """
    raw_data = audit.raw_payload if isinstance(audit.raw_payload, dict) else {}
    phone, candidate_name, language, applied_position, extra_variables, crm_lead_id, meta = _extract_lead_fields(raw_data)

    if not phone:
        # Fallback to audit's stored phone if raw_payload was minimal
        fallback_norm, fallback_err = normalize_phone_e164(audit.normalized_phone or audit.raw_phone)
        phone = fallback_norm
        if not phone:
            audit.trigger_status = "BLOCKED"
            audit.trigger_reason = f"Retry blocked: {fallback_err or meta.get('phone_error')}"
            audit.save(update_fields=["trigger_status", "trigger_reason", "updated_at"])
            return False, audit.trigger_reason

    target_agent = audit.routed_agent
    if not target_agent or not target_agent.is_active:
        should_call, city_agent, detected_city, routing_reason = resolve_agent_by_city(raw_data, fallback_agent=target_agent)
        if not should_call:
            audit.trigger_status = "SKIPPED"
            audit.call_outcome_status = "NOT_TRIGGERED"
            audit.trigger_reason = f"Retry skipped: {routing_reason}"
            audit.save(update_fields=["trigger_status", "call_outcome_status", "trigger_reason", "updated_at"])
            return False, audit.trigger_reason
        target_agent = city_agent or SarvamAgent.objects.filter(is_active=True).first()

    if not target_agent:
        audit.trigger_status = "BLOCKED"
        audit.trigger_reason = "Retry blocked: No active Sarvam Voice Agent configured."
        audit.save(update_fields=["trigger_status", "trigger_reason", "updated_at"])
        return False, audit.trigger_reason

    if target_agent.is_minutes_exhausted:
        audit.trigger_status = "BLOCKED"
        audit.trigger_reason = f"Retry blocked: Agent '{target_agent.name}' is out of minutes ({target_agent.remaining_minutes}m left)."
        audit.save(update_fields=["trigger_status", "trigger_reason", "updated_at"])
        return False, audit.trigger_reason

    call_language = str(language).strip() if language else "hi-IN"
    if not call_language or call_language.lower() in ["none", "null"]:
        call_language = "hi-IN"

    attempt_id = f"wh_retry_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    event_name = meta.get("webhook_event") or "CRM Webhook"

    call_record = SarvamCallRecord.objects.create(
        sarvam_agent=target_agent,
        attempt_id=attempt_id,
        phone_number=phone,
        candidate_name=candidate_name or audit.candidate_name or "Candidate",
        language=call_language,
        applied_position=applied_position or "Admission Counselor",
        call_type=f"Webhook (Retry): {event_name}",
        status="DIALING",
        summary={
            "received_payload": raw_data,
            "extra_variables": extra_variables,
            "crm_lead_id": crm_lead_id or audit.crm_lead_id,
            "detected_city": audit.detected_city,
            "kylas_audit_id": audit.id,
        },
    )

    sarvam_response = SarvamAgentService.trigger_outbound_call(
        phone_number=phone,
        lead_id=call_record.id,
        customer_name=call_record.candidate_name,
        language=call_language,
        sarvam_agent=target_agent,
        extra_variables=extra_variables,
    )

    is_ok, err_msg, http_status, attempts_used, interaction_id, sarvam_attempt_id = _parse_sarvam_trigger_result(sarvam_response)

    update_fields = []
    if interaction_id:
        call_record.interaction_id = str(interaction_id)
        update_fields.append("interaction_id")
    if sarvam_attempt_id:
        call_record.attempt_id = str(sarvam_attempt_id)
        update_fields.append("attempt_id")
    if not is_ok:
        call_record.status = "FAILED"
        update_fields.append("status")
    if update_fields:
        call_record.save(update_fields=update_fields)

    audit.routed_agent = target_agent
    audit.normalized_phone = phone
    audit.call_record = call_record
    audit.trigger_attempts = (audit.trigger_attempts or 0) + attempts_used
    audit.sarvam_http_status = http_status
    audit.sarvam_response = sarvam_response if isinstance(sarvam_response, dict) else {"raw": str(sarvam_response)}

    if is_ok:
        audit.trigger_status = "TRIGGERED"
        audit.call_outcome_status = "DIALING"
        audit.kylas_push_status = "PENDING"
        audit.sarvam_attempt_id = str(sarvam_attempt_id or attempt_id)
        audit.trigger_reason = f"Retry succeeded via '{target_agent.name}' (Attempt ID: {audit.sarvam_attempt_id})"
        audit.save()
        return True, audit.trigger_reason
    else:
        audit.trigger_status = "FAILED"
        audit.call_outcome_status = "FAILED"
        audit.kylas_push_status = "NOT_APPLICABLE"
        audit.trigger_reason = f"Retry failed (Sarvam API): {err_msg}"
        audit.save()
        return False, audit.trigger_reason


@csrf_exempt
@api_view(["GET", "POST"])
def incoming_trigger_webhook(request, agent_slug=None, agent_id=None):
    """
    Standalone Inbound Webhook Endpoint.
    Receives JSON webhooks from external systems (Kylas CRM, HubSpot, Web Forms, Zapier, Make.com),
    logs EVERY incoming webhook into KylasWebhookLeadAudit for 100% client reconciliation proof,
    normalizes phone numbers, initiates outbound calls via Sarvam AI (with transient retry),
    and creates a SarvamCallRecord linked directly to the audit row.

    Supported URLs:
    - POST /api/webhook/trigger-call/ (uses default active Sarvam agent)
    - POST /api/webhook/trigger-call/<slug:agent_slug>/ (uses specified agent by slug)
    - POST /api/webhook/trigger-call/agent/<int:agent_id>/ (uses specified agent by ID)
    """
    if request.method == "GET":
        return Response({
            "status": "active",
            "message": "Sarvam AI Voice Agent Incoming Webhook Endpoint is ready.",
            "supported_payloads": ["Flat JSON", "Kylas CRM Lead Webhooks", "HubSpot / Form Webhooks"],
            "sample_kylas_payload_supported": True,
        }, status=200)

    audit = None
    try:
        raw_data = {}
        # Try parsing JSON from body directly first (bypasses DRF Content-Type restrictions)
        if request.body:
            try:
                raw_data = json.loads(request.body.decode("utf-8"))
            except Exception:
                pass

        if not raw_data:
            try:
                raw_data = getattr(request, "data", {}) or {}
            except Exception:
                raw_data = {}

        if not isinstance(raw_data, dict):
            raw_data = {"raw": raw_data}

        print("\n" + "=" * 60)
        print("📥 [INCOMING TRIGGER WEBHOOK RECEIVED]")
        print(f"Target Agent Slug: {agent_slug} | Agent ID: {agent_id}")
        print(f"Payload: {json.dumps(raw_data, indent=2)}")
        print("=" * 60 + "\n")

        phone, candidate_name, language, applied_position, extra_variables, crm_lead_id, meta = _extract_lead_fields(raw_data)
        detected_center_preview, routing_source = extract_target_center(raw_data)

        # ✅ STEP 0: IMMEDIATELY LOG 100% OF INCOMING WEBHOOKS IN KylasWebhookLeadAudit
        # Guarantees full proof of every lead sent by Kylas — even if blocked, skipped, or failed!
        audit = KylasWebhookLeadAudit.objects.create(
            webhook_event=meta["webhook_event"],
            webhook_event_id=meta["webhook_event_id"],
            crm_lead_id=str(crm_lead_id) if crm_lead_id is not None else "",
            candidate_name=(candidate_name or "Valued Customer")[:255],
            raw_phone=meta["raw_phone"][:100],
            normalized_phone=(phone or "")[:50],
            campaign_name=meta["campaign_name"][:255],
            lead_city=meta["lead_city"][:255],
            detected_city=str(detected_center_preview or "")[:255],
            routing_source=str(routing_source or "")[:100],
            raw_payload=raw_data,
            trigger_status="RECEIVED",
            call_outcome_status="NOT_TRIGGERED",
            kylas_push_status="PENDING",
        )

        # 1. Validate Phone Number
        if not phone:
            err_reason = meta.get("phone_error") or "Missing required phone number in webhook payload."
            audit.trigger_status = "BLOCKED"
            audit.call_outcome_status = "NOT_TRIGGERED"
            audit.kylas_push_status = "NOT_APPLICABLE"
            audit.trigger_reason = f"Blocked (Invalid/Missing Phone): {err_reason}"
            audit.save(update_fields=["trigger_status", "call_outcome_status", "kylas_push_status", "trigger_reason", "updated_at"])
            logger.warning(f"🛑 [INCOMING WEBHOOK BLOCKED]: {err_reason} (Lead #{crm_lead_id}, Audit #{audit.id})")
            return Response({
                "status": "error",
                "code": "MISSING_OR_INVALID_PHONE_NUMBER",
                "message": err_reason,
                "audit_id": audit.id,
            }, status=200)

        clean_phone = str(phone).strip()

        target_agent = None
        if agent_slug:
            target_agent = SarvamAgent.objects.filter(slug=agent_slug, is_active=True).first()
        elif agent_id:
            target_agent = SarvamAgent.objects.filter(id=agent_id, is_active=True).first()

        if not target_agent:
            target_agent = SarvamAgent.objects.filter(is_active=True).first()

        # 2. Dynamic City-to-Agent routing & Whitelist restriction (e.g., Kylas CRM)
        should_call, city_agent, detected_city, routing_reason = resolve_agent_by_city(raw_data, fallback_agent=target_agent)

        if not should_call:
            logger.info(f"⏭️ [KYLAS WEBHOOK SKIPPED]: {routing_reason} for phone {clean_phone} (Audit #{audit.id})")
            print("\n" + "─" * 65)
            print("⏭️ [KYLAS CALL SKIPPED - CITY CALLING RESTRICTION]")
            print(f"👤 User / Lead:   {candidate_name} ({clean_phone})")
            print(f"📍 City Detected: {detected_city} (source: {routing_source})")
            print(f"🚫 Reason:        {routing_reason}")
            print(f"🧾 Audit ID:      #{audit.id}")
            print("─" * 65 + "\n")

            from conversations.models import KylasWebhookConfig
            cfg = KylasWebhookConfig.get_config()
            skipped_rec = None
            if cfg.log_skipped_calls:
                call_lang = str(language).strip() if language else "hi-IN"
                if not call_lang or call_lang.lower() in ["none", "null"]:
                    call_lang = "hi-IN"
                skipped_rec = SarvamCallRecord.objects.create(
                    sarvam_agent=city_agent or target_agent,
                    attempt_id=f"skip_{int(time.time())}_{uuid.uuid4().hex[:6]}",
                    phone_number=clean_phone,
                    candidate_name=candidate_name or "Candidate",
                    language=call_lang,
                    applied_position=applied_position or "Admission Counselor",
                    call_type=f"Webhook (Skipped): {raw_data.get('event') or 'Kylas Lead'}",
                    status="SKIPPED",
                    summary={
                        "received_payload": raw_data,
                        "extra_variables": extra_variables,
                        "crm_lead_id": crm_lead_id,
                        "detected_city": detected_city,
                        "skip_reason": routing_reason,
                        "kylas_audit_id": audit.id,
                    },
                )

            audit.detected_city = str(detected_city or "")[:255]
            audit.routed_agent = city_agent or target_agent
            audit.call_record = skipped_rec
            audit.trigger_status = "SKIPPED"
            audit.call_outcome_status = "NOT_TRIGGERED"
            audit.kylas_push_status = "NOT_APPLICABLE"
            audit.trigger_reason = routing_reason
            audit.save()

            return Response({
                "status": "skipped",
                "message": routing_reason,
                "city": detected_city,
                "call_initiated": False,
                "audit_id": audit.id,
            }, status=200)

        if city_agent:
            if target_agent and city_agent.id != target_agent.id:
                logger.info(
                    f"🎯 [KYLAS CITY ROUTER OVERRIDE]: Matched City '{detected_city}'. "
                    f"Overriding URL Agent '{target_agent.name}' (ID {target_agent.id}) -> Routed to '{city_agent.name}' (ID {city_agent.id})"
                )
            target_agent = city_agent

        if not target_agent:
            audit.detected_city = str(detected_city or "")[:255]
            audit.trigger_status = "BLOCKED"
            audit.call_outcome_status = "NOT_TRIGGERED"
            audit.kylas_push_status = "NOT_APPLICABLE"
            audit.trigger_reason = "Blocked: No active Sarvam Voice Agent configured in the system."
            audit.save()
            return Response({
                "status": "error",
                "code": "NO_ACTIVE_AGENT",
                "message": "No active Sarvam Voice Agent configured in the system.",
                "audit_id": audit.id,
            }, status=200)

        if target_agent.is_minutes_exhausted:
            msg_exhausted = f"Call minutes limit reached for agent '{target_agent.name}'. Remaining: {target_agent.remaining_minutes}m."
            logger.warning(f"🛑 [INCOMING WEBHOOK BLOCKED]: {msg_exhausted} (Audit #{audit.id})")
            audit.detected_city = str(detected_city or "")[:255]
            audit.routed_agent = target_agent
            audit.trigger_status = "BLOCKED"
            audit.call_outcome_status = "NOT_TRIGGERED"
            audit.kylas_push_status = "NOT_APPLICABLE"
            audit.trigger_reason = f"Blocked (Minutes Exhausted): {msg_exhausted}"
            audit.save()
            return Response({
                "status": "error",
                "code": "MINUTES_EXHAUSTED",
                "message": msg_exhausted,
                "remaining_minutes": target_agent.remaining_minutes,
                "audit_id": audit.id,
            }, status=200)

        attempt_id = f"wh_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        event_name = meta["webhook_event"]

        call_language = str(language).strip() if language else "hi-IN"
        if not call_language or call_language.lower() in ["none", "null"]:
            call_language = "hi-IN"

        candidate_name = candidate_name or "Candidate"
        applied_position = applied_position or "Admission Counselor"

        call_record = SarvamCallRecord.objects.create(
            sarvam_agent=target_agent,
            attempt_id=attempt_id,
            phone_number=clean_phone,
            candidate_name=candidate_name,
            language=call_language,
            applied_position=applied_position,
            call_type=f"Webhook: {event_name}",
            status="DIALING",
            summary={
                "received_payload": raw_data,
                "extra_variables": extra_variables,
                "crm_lead_id": crm_lead_id,
                "detected_city": detected_city,
                "kylas_audit_id": audit.id,
            },
        )

        logger.info(
            f"📱 [INCOMING WEBHOOK]: Initiating call for '{candidate_name}' ({clean_phone}) "
            f"via Agent '{target_agent.name}' (Record #{call_record.id}, Audit #{audit.id})"
        )
        print("\n" + "─" * 65)
        print("🎯 [KYLAS CALL TRIGGERED BY CITY ROUTER]")
        print(f"👤 User / Lead:  {candidate_name} ({clean_phone})")
        print(f"📍 City Matched: {detected_city or 'None (Default Fallback)'} (source: {routing_source})")
        print(f"🎙️ Voice Agent:  {target_agent.name} (ID: {target_agent.id})")
        print(f"📋 Record ID:    #{call_record.id} | Audit ID: #{audit.id} | Status: DIALING")
        print("─" * 65 + "\n")

        sarvam_response = SarvamAgentService.trigger_outbound_call(
            phone_number=clean_phone,
            lead_id=call_record.id,
            customer_name=candidate_name,
            language=call_language,
            sarvam_agent=target_agent,
            extra_variables=extra_variables,
        )

        is_call_success, sarvam_error_msg, http_status, attempts_used, interaction_id, sarvam_attempt_id = _parse_sarvam_trigger_result(sarvam_response)

        update_fields = []
        if interaction_id:
            call_record.interaction_id = str(interaction_id)
            update_fields.append("interaction_id")
        if sarvam_attempt_id:
            call_record.attempt_id = str(sarvam_attempt_id)
            update_fields.append("attempt_id")
        if not is_call_success:
            call_record.status = "FAILED"
            update_fields.append("status")
        if update_fields:
            call_record.save(update_fields=update_fields)

        # Update audit record with exact trigger result & Sarvam API proof
        audit.detected_city = str(detected_city or "")[:255]
        audit.routed_agent = target_agent
        audit.call_record = call_record
        audit.trigger_attempts = attempts_used
        audit.sarvam_http_status = http_status
        audit.sarvam_response = sarvam_response if isinstance(sarvam_response, dict) else {"raw": str(sarvam_response)}
        if interaction_id:
            audit.interaction_id = str(interaction_id)

        if is_call_success:
            audit.trigger_status = "TRIGGERED"
            audit.call_outcome_status = "DIALING"
            audit.kylas_push_status = "PENDING"
            audit.sarvam_attempt_id = str(sarvam_attempt_id or attempt_id)
            audit.trigger_reason = (
                f"Call triggered via '{target_agent.name}' (Attempt ID: {audit.sarvam_attempt_id}, "
                f"HTTP {http_status or 200}, Attempts: {attempts_used})"
            )
        else:
            audit.trigger_status = "FAILED"
            audit.call_outcome_status = "FAILED"
            audit.kylas_push_status = "NOT_APPLICABLE"
            audit.trigger_reason = f"Sarvam API error (HTTP {http_status}): {sarvam_error_msg}"
        audit.save()

        status_flag = "success" if is_call_success else "api_auth_error"
        msg = (
            f"Sarvam voice agent call initiated to {candidate_name} ({clean_phone})"
            if is_call_success
            else f"Webhook parsed successfully, but Sarvam API returned error: {sarvam_error_msg}. Please check Agent '{target_agent.name}' configuration/balance."
        )

        return Response({
            "status": status_flag,
            "message": msg,
            "data": {
                "audit_id": audit.id,
                "call_record_id": call_record.id,
                "attempt_id": str(sarvam_attempt_id or attempt_id),
                "agent": target_agent.name,
                "agent_slug": target_agent.slug,
                "candidate_name": candidate_name,
                "phone_number": clean_phone,
                "status": call_record.status,
                "extracted_variables": extra_variables,
                "sarvam_response": sarvam_response,
            },
        }, status=200)

    except Exception as e:
        logger.error(f"❌ [INCOMING WEBHOOK ERROR]: {str(e)}", exc_info=True)
        if audit:
            try:
                audit.trigger_status = "FAILED"
                audit.call_outcome_status = "FAILED"
                audit.kylas_push_status = "NOT_APPLICABLE"
                audit.trigger_reason = f"Internal Exception: {str(e)}"
                audit.save(update_fields=["trigger_status", "call_outcome_status", "kylas_push_status", "trigger_reason", "updated_at"])
            except Exception:
                pass
        # Return HTTP 200 so Kylas CRM never auto-deactivates the webhook on a transient exception
        return Response({
            "status": "error",
            "code": "INTERNAL_SERVER_ERROR",
            "message": str(e),
            "audit_id": audit.id if audit else None,
        }, status=200)


# =====================================================================
# 📊 KYLAS WEBHOOK AUDIT, PROOF REPORT EXPORT & LEAD RECONCILIATION APIs
# =====================================================================

def _filter_kylas_audit_queryset(request):
    """Shared filter builder for JSON audit view and CSV proof export."""
    qs = KylasWebhookLeadAudit.objects.select_related("routed_agent", "call_record").all()

    date_str = (request.GET.get("date") or "").strip()
    start_date_str = (request.GET.get("start_date") or "").strip()
    end_date_str = (request.GET.get("end_date") or "").strip()
    days_str = (request.GET.get("days") or "").strip()

    if date_str:
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
            start_dt = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST_TZ)
            end_dt = start_dt + timedelta(days=1)
            qs = qs.filter(received_at__gte=start_dt, received_at__lt=end_dt)
        except Exception:
            pass
    else:
        if start_date_str:
            try:
                sd = datetime.strptime(start_date_str, "%Y-%m-%d").date()
                qs = qs.filter(received_at__gte=datetime(sd.year, sd.month, sd.day, 0, 0, 0, tzinfo=IST_TZ))
            except Exception:
                pass
        if end_date_str:
            try:
                ed = datetime.strptime(end_date_str, "%Y-%m-%d").date()
                qs = qs.filter(received_at__lt=datetime(ed.year, ed.month, ed.day, 0, 0, 0, tzinfo=IST_TZ) + timedelta(days=1))
            except Exception:
                pass
        if days_str and not start_date_str and not end_date_str:
            try:
                qs = qs.filter(received_at__gte=timezone.now() - timedelta(days=int(days_str)))
            except Exception:
                pass

    phone_q = (request.GET.get("phone") or "").strip()
    if phone_q:
        clean_digits = "".join(ch for ch in phone_q if ch.isdigit())[-10:]
        if clean_digits:
            qs = qs.filter(Q(normalized_phone__icontains=clean_digits) | Q(raw_phone__icontains=clean_digits))
        else:
            qs = qs.filter(Q(normalized_phone__icontains=phone_q) | Q(raw_phone__icontains=phone_q))

    lead_id_q = (request.GET.get("lead_id") or "").strip()
    if lead_id_q:
        qs = qs.filter(crm_lead_id=lead_id_q)

    trigger_status_q = (request.GET.get("trigger_status") or "").strip().upper()
    if trigger_status_q:
        qs = qs.filter(trigger_status=trigger_status_q)

    call_outcome_q = (request.GET.get("call_outcome") or "").strip().upper()
    if call_outcome_q:
        qs = qs.filter(call_outcome_status=call_outcome_q)

    city_q = (request.GET.get("city") or "").strip()
    if city_q:
        qs = qs.filter(
            Q(detected_city__icontains=city_q)
            | Q(campaign_name__icontains=city_q)
            | Q(lead_city__icontains=city_q)
        )

    agent_q = (request.GET.get("agent") or "").strip()
    if agent_q:
        qs = qs.filter(Q(routed_agent__name__icontains=agent_q) | Q(routed_agent__slug__icontains=agent_q))

    return qs


def _check_audit_access(request):
    if not request.user or not request.user.is_authenticated:
        return Response({"error": "Authentication required"}, status=401)
    if not (request.user.is_staff or request.user.is_superuser):
        return Response({"error": "Staff or Admin access required"}, status=403)
    return None


def _fmt_ist(dt):
    if not dt:
        return ""
    try:
        return dt.astimezone(IST_TZ).strftime("%Y-%m-%d %H:%M:%S IST")
    except Exception:
        return str(dt)


@api_view(["GET"])
def kylas_webhook_audit_api(request):
    """
    Returns full summary stats + lead-by-lead proof of every Kylas webhook received,
    whether a call was triggered, whether it connected or went unanswered, and Kylas push status.
    GET /api/kylas/webhook-audit/
    """
    denied = _check_audit_access(request)
    if denied:
        return denied

    qs = _filter_kylas_audit_queryset(request)
    limit = min(int(request.GET.get("limit", 500) or 500), 5000)

    total_received = qs.count()
    total_triggered = qs.filter(trigger_status="TRIGGERED").count()
    total_skipped = qs.filter(trigger_status="SKIPPED").count()
    total_blocked = qs.filter(trigger_status="BLOCKED").count()
    total_failed = qs.filter(trigger_status="FAILED").count()

    total_connected = qs.filter(call_outcome_status="CONNECTED").count()
    total_no_answer = qs.filter(call_outcome_status="NO_ANSWER").count()
    total_busy = qs.filter(call_outcome_status="BUSY").count()
    total_rejected = qs.filter(call_outcome_status="REJECTED").count()
    total_not_connected = total_no_answer + total_busy + total_rejected
    total_dialing = qs.filter(call_outcome_status="DIALING").count()

    kylas_push_success = qs.filter(kylas_push_status="SUCCESS").count()
    kylas_push_error = qs.filter(kylas_push_status="ERROR").count()

    records = []
    for a in qs[:limit]:
        records.append({
            "audit_id": a.id,
            "received_at_ist": _fmt_ist(a.received_at),
            "crm_lead_id": a.crm_lead_id,
            "candidate_name": a.candidate_name,
            "raw_phone": a.raw_phone,
            "normalized_phone": a.normalized_phone,
            "campaign_name": a.campaign_name,
            "lead_city": a.lead_city,
            "detected_city": a.detected_city,
            "routing_source": a.routing_source,
            "routed_agent": a.routed_agent.name if a.routed_agent else "",
            "call_triggered": a.trigger_status == "TRIGGERED",
            "trigger_status": a.trigger_status,
            "trigger_reason": a.trigger_reason,
            "trigger_attempts": a.trigger_attempts,
            "sarvam_attempt_id": a.sarvam_attempt_id,
            "sarvam_http_status": a.sarvam_http_status,
            "call_record_id": a.call_record_id,
            "call_outcome_status": a.call_outcome_status,
            "cdr_received": a.cdr_received,
            "cdr_received_at_ist": _fmt_ist(a.cdr_received_at),
            "interaction_id": a.interaction_id,
            "call_duration_seconds": a.call_duration_seconds,
            "lead_temperature": a.lead_temperature,
            "call_summary": a.call_summary,
            "recording_url": a.recording_url,
            "kylas_push_status": a.kylas_push_status,
            "kylas_call_log_id": a.kylas_call_log_id,
            "kylas_push_error": a.kylas_push_error,
            "kylas_temp_sync_status": a.kylas_temp_sync_status,
        })

    return Response({
        "summary": {
            "total_webhooks_received": total_received,
            "total_calls_triggered": total_triggered,
            "total_connected": total_connected,
            "total_not_connected": total_not_connected,
            "not_connected_breakdown": {
                "no_answer": total_no_answer,
                "busy": total_busy,
                "rejected": total_rejected,
            },
            "total_dialing_awaiting_cdr": total_dialing,
            "total_skipped": total_skipped,
            "total_blocked": total_blocked,
            "total_failed": total_failed,
            "kylas_push_success": kylas_push_success,
            "kylas_push_error": kylas_push_error,
        },
        "count_returned": len(records),
        "records": records,
    }, status=200)


@api_view(["GET"])
def kylas_webhook_audit_export_api(request):
    """
    Exports filtered KylasWebhookLeadAudit rows as a Client Proof CSV report.
    GET /api/kylas/webhook-audit/export/
    """
    denied = _check_audit_access(request)
    if denied:
        return denied

    qs = _filter_kylas_audit_queryset(request)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Audit ID",
        "Webhook Received (IST)",
        "Kylas Lead ID",
        "Lead Name",
        "Raw Phone (From Kylas)",
        "Normalized Phone (Dialed)",
        "Campaign / Center",
        "Lead City",
        "Detected City",
        "Routing Source",
        "Assigned Agent",
        "Call Triggered?",
        "Trigger Status",
        "Trigger Reason / Error",
        "Sarvam Attempt ID",
        "Sarvam HTTP Status",
        "CDR Received?",
        "Call Outcome Status",
        "Duration (sec)",
        "Interaction ID",
        "Lead Temperature",
        "AI Call Summary",
        "Recording URL",
        "Kylas CRM Push Status",
        "Kylas Call Log ID",
        "Kylas Push Error",
        "Kylas Temp Sync",
    ])

    for a in qs.iterator(chunk_size=500):
        writer.writerow([
            a.id,
            _fmt_ist(a.received_at),
            a.crm_lead_id,
            a.candidate_name,
            a.raw_phone,
            a.normalized_phone,
            a.campaign_name,
            a.lead_city,
            a.detected_city,
            a.routing_source,
            a.routed_agent.name if a.routed_agent else "",
            "YES" if a.trigger_status == "TRIGGERED" else "NO",
            a.trigger_status,
            a.trigger_reason,
            a.sarvam_attempt_id,
            a.sarvam_http_status or "",
            "YES" if a.cdr_received else "NO",
            a.call_outcome_status,
            a.call_duration_seconds,
            a.interaction_id,
            a.lead_temperature,
            a.call_summary,
            a.recording_url,
            a.kylas_push_status,
            a.kylas_call_log_id,
            a.kylas_push_error,
            a.kylas_temp_sync_status,
        ])

    filename = f"kylas_webhook_proof_report_{timezone.now().astimezone(IST_TZ).strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


@api_view(["POST"])
def kylas_webhook_reconcile_api(request):
    """
    Client Dispute Reconciliation API:
    Accepts {"phones": ["9876543210", ...], "lead_ids": ["57383438", ...]}
    and returns exact, verifiable proof for every single lead — checking both
    KylasWebhookLeadAudit and historical SarvamCallRecord entries.
    POST /api/kylas/webhook-audit/reconcile/
    """
    denied = _check_audit_access(request)
    if denied:
        return denied

    body = request.data if isinstance(request.data, dict) else {}
    phones = body.get("phones") or []
    lead_ids = body.get("lead_ids") or []

    results = []

    def _classify_audit(a: KylasWebhookLeadAudit):
        if a.trigger_status == "TRIGGERED":
            if a.call_outcome_status == "CONNECTED":
                verdict = "TRIGGERED_AND_CONNECTED"
            elif a.call_outcome_status in ("NO_ANSWER", "BUSY", "REJECTED"):
                verdict = "TRIGGERED_NOT_CONNECTED"
            elif a.call_outcome_status == "DIALING":
                verdict = "TRIGGERED_AWAITING_CDR"
            else:
                verdict = "TRIGGERED_CALL_FAILED"
        elif a.trigger_status == "SKIPPED":
            verdict = "SKIPPED_BY_CITY_OR_CONFIG_RULE"
        elif a.trigger_status == "BLOCKED":
            verdict = "BLOCKED_BEFORE_CALL"
        else:
            verdict = "TRIGGER_FAILED_SARVAM_ERROR"

        return {
            "verdict": verdict,
            "source": "KylasWebhookLeadAudit",
            "audit_id": a.id,
            "received_at_ist": _fmt_ist(a.received_at),
            "crm_lead_id": a.crm_lead_id,
            "candidate_name": a.candidate_name,
            "phone": a.normalized_phone or a.raw_phone,
            "detected_city": a.detected_city,
            "routed_agent": a.routed_agent.name if a.routed_agent else "",
            "call_triggered": a.trigger_status == "TRIGGERED",
            "trigger_status": a.trigger_status,
            "trigger_reason": a.trigger_reason,
            "sarvam_attempt_id": a.sarvam_attempt_id,
            "call_outcome_status": a.call_outcome_status,
            "call_duration_seconds": a.call_duration_seconds,
            "kylas_push_status": a.kylas_push_status,
            "kylas_call_log_id": a.kylas_call_log_id,
        }

    def _classify_legacy_call_record(r: SarvamCallRecord):
        st = (r.status or "").upper()
        if st == "SKIPPED":
            verdict = "SKIPPED_BY_CITY_OR_CONFIG_RULE"
            triggered = False
        elif st == "FAILED":
            verdict = "TRIGGER_FAILED_SARVAM_ERROR"
            triggered = False
        elif r.duration_seconds and r.duration_seconds > 0:
            verdict = "TRIGGERED_AND_CONNECTED"
            triggered = True
        elif st in ("DIALING", "PENDING", "QUEUED"):
            verdict = "TRIGGERED_AWAITING_CDR"
            triggered = True
        else:
            verdict = "TRIGGERED_NOT_CONNECTED"
            triggered = True

        s_dict = r.summary if isinstance(r.summary, dict) else {}
        return {
            "verdict": verdict,
            "source": "SarvamCallRecord (Historical)",
            "call_record_id": r.id,
            "received_at_ist": _fmt_ist(r.created_at),
            "crm_lead_id": str(s_dict.get("crm_lead_id") or ""),
            "candidate_name": r.candidate_name,
            "phone": r.phone_number,
            "detected_city": str(s_dict.get("detected_city") or ""),
            "routed_agent": r.sarvam_agent.name if r.sarvam_agent else "",
            "call_triggered": triggered,
            "trigger_status": st,
            "trigger_reason": str(s_dict.get("skip_reason") or r.call_type or ""),
            "sarvam_attempt_id": r.attempt_id or "",
            "call_outcome_status": "CONNECTED" if (r.duration_seconds or 0) > 0 else st,
            "call_duration_seconds": r.duration_seconds or 0.0,
            "kylas_push_status": (s_dict.get("kylas_sync") or {}).get("status", "") if isinstance(s_dict.get("kylas_sync"), dict) else "",
        }

    for lid in lead_ids:
        lid_str = str(lid).strip()
        if not lid_str:
            continue
        audits = list(KylasWebhookLeadAudit.objects.select_related("routed_agent").filter(crm_lead_id=lid_str).order_by("-received_at")[:5])
        if audits:
            results.append({"query_lead_id": lid_str, "webhook_received": True, "matches": [_classify_audit(a) for a in audits]})
            continue

        # Fallback to historical SarvamCallRecord
        legacy = list(
            SarvamCallRecord.objects.select_related("sarvam_agent")
            .filter(Q(summary__crm_lead_id=lid_str) | Q(summary__crm_lead_id=int(lid_str) if lid_str.isdigit() else -1))
            .order_by("-created_at")[:5]
        )
        if legacy:
            results.append({"query_lead_id": lid_str, "webhook_received": True, "matches": [_classify_legacy_call_record(r) for r in legacy]})
        else:
            results.append({
                "query_lead_id": lid_str,
                "webhook_received": False,
                "verdict": "WEBHOOK_NEVER_RECEIVED_FROM_KYLAS",
                "matches": [],
            })

    for raw_p in phones:
        p_str = str(raw_p).strip()
        clean_10 = "".join(ch for ch in p_str if ch.isdigit())[-10:]
        if not clean_10:
            continue
        audits = list(
            KylasWebhookLeadAudit.objects.select_related("routed_agent")
            .filter(Q(normalized_phone__icontains=clean_10) | Q(raw_phone__icontains=clean_10))
            .order_by("-received_at")[:5]
        )
        if audits:
            results.append({"query_phone": p_str, "webhook_received": True, "matches": [_classify_audit(a) for a in audits]})
            continue

        legacy = list(
            SarvamCallRecord.objects.select_related("sarvam_agent")
            .filter(phone_number__icontains=clean_10, call_type__icontains="Webhook")
            .order_by("-created_at")[:5]
        )
        if legacy:
            results.append({"query_phone": p_str, "webhook_received": True, "matches": [_classify_legacy_call_record(r) for r in legacy]})
        else:
            results.append({
                "query_phone": p_str,
                "webhook_received": False,
                "verdict": "WEBHOOK_NEVER_RECEIVED_FROM_KYLAS",
                "matches": [],
            })

    return Response({
        "total_checked": len(results),
        "webhook_received_count": sum(1 for r in results if r.get("webhook_received")),
        "webhook_never_received_count": sum(1 for r in results if not r.get("webhook_received")),
        "results": results,
    }, status=200)
