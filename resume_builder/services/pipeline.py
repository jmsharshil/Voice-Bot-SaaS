"""
Resume Builder Pipeline
=======================
Orchestrates per-agent isolation, transcript extraction, PDF generation,
and storage on GeneratedResume.
"""

import logging
import re
import threading
from django.core.files.base import ContentFile
from django.db import close_old_connections

from conversations.models import SarvamCallRecord
from resume_builder.models import AgentResumeConfig, GeneratedResume
from resume_builder.services.extractor import extract_resume_data
from resume_builder.services.pdf_generator import generate_resume_pdf

logger = logging.getLogger(__name__)


def get_active_resume_config(call_record: SarvamCallRecord):
    """
    Returns the active AgentResumeConfig for this call record's SarvamAgent,
    or None if resume building is not enabled for this agent.
    """
    if not call_record or not call_record.sarvam_agent_id:
        return None
    return (
        AgentResumeConfig.objects
        .filter(sarvam_agent_id=call_record.sarvam_agent_id, is_active=True)
        .first()
    )


def _safe_filename(name: str, call_record_id: int) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "").strip()).strip("_")
    if not base:
        base = f"Candidate_{call_record_id}"
    return f"Resume_{base}_{call_record_id}.pdf"


_CDR_RESUME_KEYS = (
    "candidate_name", "email_address", "current_city",
    "education_details", "work_experience_details", "skills", "call_summary",
)


def _has_cdr_resume_fields(cdr_payload: dict = None, call_record=None) -> bool:
    for source in (cdr_payload, getattr(call_record, "summary", None)):
        if isinstance(source, dict):
            for k in _CDR_RESUME_KEYS:
                val = source.get(k)
                if val and str(val).strip():
                    return True
    return False


def _run_resume_pipeline(call_record_id: int, force: bool = False, cdr_payload: dict = None):
    close_old_connections()
    try:
        call_record = (
            SarvamCallRecord.objects
            .select_related("sarvam_agent")
            .filter(id=call_record_id)
            .first()
        )
        if not call_record:
            return

        config = get_active_resume_config(call_record)
        if not config:
            return

        transcript = (call_record.transcript or "").strip()
        has_cdr_fields = _has_cdr_resume_fields(cdr_payload=cdr_payload, call_record=call_record)
        if len(transcript) < config.min_transcript_chars and not has_cdr_fields:
            logger.info(
                "📄 [RESUME BUILDER]: Call #%s has insufficient transcript (%s < %s) and no CDR resume fields, skipping.",
                call_record.id, len(transcript), config.min_transcript_chars,
            )
            return

        existing = GeneratedResume.objects.filter(call_record=call_record).first()
        if existing and existing.status == "READY" and existing.pdf_file and not force:
            return

        resume_obj, _ = GeneratedResume.objects.get_or_create(
            call_record=call_record,
            defaults={
                "sarvam_agent": call_record.sarvam_agent,
                "candidate_phone": call_record.phone_number or "",
                "status": "PENDING",
            },
        )
        resume_obj.sarvam_agent = call_record.sarvam_agent
        resume_obj.status = "PENDING"
        resume_obj.error_message = ""
        resume_obj.save(update_fields=["sarvam_agent", "status", "error_message", "updated_at"])

        extracted = extract_resume_data(transcript, call_record=call_record, cdr_payload=cdr_payload)
        resume_obj.structured_data = extracted
        resume_obj.candidate_name = extracted.get("full_name") or ""
        resume_obj.candidate_email = extracted.get("email") or ""
        resume_obj.candidate_phone = extracted.get("phone") or call_record.phone_number or ""

        if not extracted.get("has_sufficient_data"):
            resume_obj.status = "SKIPPED"
            resume_obj.save(update_fields=[
                "structured_data", "candidate_name", "candidate_email",
                "candidate_phone", "status", "updated_at",
            ])
            logger.info("📄 [RESUME BUILDER]: Call #%s skipped (insufficient resume data).", call_record.id)
            return

        pdf_bytes = generate_resume_pdf(
            extracted,
            accent_color=config.accent_color,
            template_style=config.template_style,
        )
        filename = _safe_filename(resume_obj.candidate_name, call_record.id)
        if resume_obj.pdf_file:
            try:
                resume_obj.pdf_file.delete(save=False)
            except Exception:
                pass
        resume_obj.pdf_file.save(filename, ContentFile(pdf_bytes), save=False)
        resume_obj.status = "READY"
        resume_obj.save()

        logger.info(
            "✅ [RESUME BUILDER]: Generated Resume PDF '%s' for Call #%s (Agent: %s)",
            filename, call_record.id, call_record.sarvam_agent.name,
        )

        # Phase 2: Auto-send generated Resume PDF via WhatsApp if enabled for this agent
        if config.auto_send_whatsapp:
            try:
                from resume_builder.services.whatsapp_sender import send_resume_whatsapp
                send_resume_whatsapp(resume_obj, config=config)
            except Exception as wa_err:
                logger.warning("⚠️ [RESUME WHATSAPP]: Post-PDF WhatsApp trigger error for Call #%s: %s", call_record.id, wa_err)
    except Exception as exc:
        logger.exception("⚠️ [RESUME BUILDER]: Failed for Call #%s: %s", call_record_id, exc)
        try:
            GeneratedResume.objects.filter(call_record_id=call_record_id).update(
                status="FAILED",
                error_message=str(exc)[:1000],
            )
        except Exception:
            pass
    finally:
        close_old_connections()


def process_resume_for_call(call_record_or_id, async_mode: bool = True, force: bool = False, cdr_payload: dict = None):
    """
    Entrypoint called from Sarvam CDR webhook and Call Reconciler.
    Fast-exits immediately if the call's agent has no active AgentResumeConfig.
    """
    call_record_id = call_record_or_id.id if hasattr(call_record_or_id, "id") else int(call_record_or_id)

    # Fast check in caller thread to avoid spawning threads for non-resume agents
    if hasattr(call_record_or_id, "sarvam_agent_id"):
        if not get_active_resume_config(call_record_or_id):
            return

    if async_mode:
        t = threading.Thread(
            target=_run_resume_pipeline,
            args=(call_record_id, force, cdr_payload),
            daemon=True,
            name=f"ResumeBuilder-{call_record_id}",
        )
        t.start()
    else:
        _run_resume_pipeline(call_record_id, force=force, cdr_payload=cdr_payload)
