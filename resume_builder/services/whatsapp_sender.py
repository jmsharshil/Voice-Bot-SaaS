"""
Resume WhatsApp Delivery Service
================================
Automatically sends a candidate's generated Resume PDF via Meta WhatsApp Cloud API
using the SarvamAgent's dedicated AgentWhatsAppConfig.
"""

import logging
import re
from django.utils import timezone

from resume_builder.models import AgentResumeConfig, GeneratedResume
from whatsapp_automation.models import AgentWhatsAppConfig, WhatsAppMessageLog
from whatsapp_automation.services.crypto import SecretEncryptionError
from whatsapp_automation.services.meta_client import MetaWhatsAppClient, normalize_whatsapp_phone

logger = logging.getLogger(__name__)


def _clean_display_filename(resume_obj: GeneratedResume) -> str:
    name_part = re.sub(r"[^A-Za-z0-9]+", "_", str(resume_obj.candidate_name or "").strip()).strip("_")
    if name_part:
        return f"Resume_{name_part}.pdf"
    return "Resume.pdf"


def send_resume_whatsapp(resume_obj: GeneratedResume, config: AgentResumeConfig = None) -> bool:
    """
    Sends the generated Resume PDF to the candidate on WhatsApp.
    Returns True if sent successfully, False otherwise.
    """
    if not resume_obj or resume_obj.status != "READY" or not resume_obj.pdf_file:
        return False

    if resume_obj.whatsapp_status == "SENT":
        return True

    if config is None and resume_obj.sarvam_agent_id:
        config = AgentResumeConfig.objects.filter(
            sarvam_agent_id=resume_obj.sarvam_agent_id,
            is_active=True,
        ).first()

    if not config or not config.auto_send_whatsapp:
        return False

    wa_config = AgentWhatsAppConfig.objects.filter(
        agent_id=resume_obj.sarvam_agent_id,
        is_active=True,
    ).first()
    if not wa_config:
        resume_obj.whatsapp_status = "SKIPPED"
        resume_obj.whatsapp_error = "No active AgentWhatsAppConfig for this agent."
        resume_obj.save(update_fields=["whatsapp_status", "whatsapp_error", "updated_at"])
        logger.info("⏭️ [RESUME WHATSAPP]: Skipped Call #%s (no active AgentWhatsAppConfig).", resume_obj.call_record_id)
        return False

    raw_phone = (resume_obj.candidate_phone or "").strip()
    if not raw_phone or raw_phone.lower() in {"unknown", "n/a", "none", "null"}:
        raw_phone = (getattr(resume_obj.call_record, "phone_number", "") or "").strip()

    clean_phone = normalize_whatsapp_phone(raw_phone)
    if not clean_phone or len(clean_phone) < 10:
        resume_obj.whatsapp_status = "SKIPPED"
        resume_obj.whatsapp_error = f"Invalid or missing candidate phone number: '{raw_phone}'"
        resume_obj.save(update_fields=["whatsapp_status", "whatsapp_error", "updated_at"])
        logger.info("⏭️ [RESUME WHATSAPP]: Skipped Call #%s (missing/invalid phone '%s').", resume_obj.call_record_id, raw_phone)
        return False

    try:
        access_token = wa_config.get_decrypted_access_token()
        app_secret = wa_config.get_decrypted_app_secret()
    except SecretEncryptionError as err:
        resume_obj.whatsapp_status = "FAILED"
        resume_obj.whatsapp_error = str(err)
        resume_obj.save(update_fields=["whatsapp_status", "whatsapp_error", "updated_at"])
        return False

    client = MetaWhatsAppClient(
        phone_number_id=wa_config.phone_number_id,
        access_token=access_token,
        api_version=wa_config.api_version,
        app_secret=app_secret,
    )

    display_filename = _clean_display_filename(resume_obj)
    template_name = (config.whatsapp_template_name or "resume").strip()
    language_code = (config.whatsapp_language_code or "en").strip()

    # Upload PDF bytes to Meta Media API first (works for private Azure Blob & localhost)
    media_id = None
    media_url = None
    try:
        with resume_obj.pdf_file.open("rb") as fh:
            pdf_bytes = fh.read()
        upload_res = client.upload_media(pdf_bytes, filename=display_filename, mime_type="application/pdf")
        if upload_res.get("success"):
            media_id = upload_res.get("media_id")
        else:
            logger.warning("⚠️ [RESUME WHATSAPP]: Meta media upload failed (%s), checking public URL fallback.", upload_res.get("error"))
    except Exception as read_err:
        logger.warning("⚠️ [RESUME WHATSAPP]: Could not read PDF bytes for upload (%s).", read_err)

    if not media_id:
        try:
            candidate_url = str(resume_obj.pdf_file.url or "")
            if candidate_url.startswith("https://"):
                media_url = candidate_url
        except Exception:
            media_url = None

    if not media_id and not media_url:
        resume_obj.whatsapp_status = "FAILED"
        resume_obj.whatsapp_error = "Could not upload PDF to Meta Media API or resolve HTTPS URL."
        resume_obj.save(update_fields=["whatsapp_status", "whatsapp_error", "updated_at"])
        return False

    res = client.send_template_message(
        to_phone=clean_phone,
        template_name=template_name,
        language_code=language_code,
        body_parameters=[],
        header_type="DOCUMENT",
        header_media_id=media_id,
        header_media_url=media_url,
        header_filename=display_filename,
        timeout=12,
    )

    WhatsAppMessageLog.objects.create(
        agent=resume_obj.sarvam_agent,
        call_record=resume_obj.call_record,
        rule=None,
        trigger_type="POST_CALL",
        template_name=template_name,
        recipient_phone=clean_phone,
        status="SENT" if res.get("success") else "FAILED",
        meta_message_id=res.get("message_id", "") or "",
        payload_sent=res.get("payload_sent", {}) or {},
        meta_response=res.get("response", {}) or {},
        error_message="" if res.get("success") else str(res.get("error") or "Unknown Meta API error"),
    )

    if res.get("success"):
        resume_obj.whatsapp_status = "SENT"
        resume_obj.whatsapp_sent_at = timezone.now()
        resume_obj.whatsapp_error = ""
        resume_obj.save(update_fields=["whatsapp_status", "whatsapp_sent_at", "whatsapp_error", "updated_at"])
        logger.info("✅ [RESUME WHATSAPP]: Sent '%s' via template '%s' (%s) to %s", display_filename, template_name, language_code, clean_phone)
        return True

    resume_obj.whatsapp_status = "FAILED"
    resume_obj.whatsapp_error = str(res.get("error") or "Meta API error")[:1000]
    resume_obj.save(update_fields=["whatsapp_status", "whatsapp_error", "updated_at"])
    logger.error("❌ [RESUME WHATSAPP]: Failed to send to %s: %s", clean_phone, resume_obj.whatsapp_error)
    return False
