"""
Optimal Multi-Agent Sarvam Call Reconciler
==========================================
Background worker that periodically reconciles unsettled SarvamCallRecords
(e.g., stuck in DIALING/PENDING/IN_PROGRESS/QUEUED due to missed or delayed webhooks)
against Sarvam's Analytics API.

Efficiency guarantees for multi-agent production servers:
- Queries ONLY agents that currently have unsettled calls (0 API calls for idle agents).
- Makes at most ONE `list_interactions` API call per active agent per cycle (batched).
- Automatically updates SarvamCallRecord (duration, transcript, audio, status),
  triggers AI summary/tags if missing, and syncs SarvamCampaignLead -> ANSWERED
  so answered customers are never retried in Stage 2 / Stage 3.
"""

import logging
import threading
import time
from collections import defaultdict
from datetime import timedelta

from django.db import close_old_connections
from django.db.models import Q
from django.utils import timezone

logger = logging.getLogger(__name__)

_RECONCILER_STARTED = False
_RECONCILER_LOCK = threading.Lock()

ANSWERED_STATUSES = {
    "ANSWERED", "COMPLETED", "INTERESTED", "HIGH_INTENT",
    "NOT_INTERESTED", "CALLBACK", "CALL_DISCONNECTED",
    "GENERAL_INQUIRY", "MISMATCH",
}
CARRIER_MISSED_STATUSES = {
    "NO_ANSWER", "BUSY", "FAILED", "UNREACHABLE", "CANCELLED",
    "MISSED", "REJECTED", "NOT_ANSWERED", "TIMEOUT",
}


def _match_remote_item(rec, remote_items, SarvamCallRecord):
    """Matches a local SarvamCallRecord to a Sarvam Analytics API item."""
    # 1. Exact interaction_id
    if rec.interaction_id:
        tail = str(rec.interaction_id).split("/")[-1]
        for item in remote_items:
            iid = item.get("interaction_id") or item.get("id")
            if iid and (iid == rec.interaction_id or (tail and str(iid).endswith(tail))):
                return item

    # 2. Exact attempt_id / job_id
    if rec.attempt_id:
        att = str(rec.attempt_id).strip()
        for item in remote_items:
            ijob = item.get("job_id") or item.get("jobId") or item.get("attempt_id") or item.get("attemptId")
            if ijob and str(ijob).strip() == att:
                return item

    # 3. Phone number + timestamp proximity (-20s to +900s after call creation)
    clean_p = "".join(filter(str.isdigit, str(rec.phone_number or "")))[-10:]
    if clean_p:
        from django.utils.dateparse import parse_datetime
        for item in remote_items:
            iid = item.get("interaction_id") or item.get("id")
            if iid and SarvamCallRecord.objects.filter(interaction_id=iid).exclude(id=rec.id).exists():
                continue
            icontact = item.get("user_contact") or item.get("user_phone_number") or item.get("phone_number") or ""
            if "".join(filter(str.isdigit, str(icontact)))[-10:] != clean_p:
                continue
            item_start = item.get("start_datetime") or item.get("attempted_at")
            if item_start:
                try:
                    dt_val = parse_datetime(str(item_start))
                    if dt_val:
                        if dt_val.tzinfo is None:
                            dt_val = timezone.make_aware(dt_val, timezone.utc)
                        sec_diff = (dt_val - rec.created_at).total_seconds()
                        if -20 <= sec_diff <= 900:
                            return item
                except Exception:
                    pass
    return None


def _sync_campaign_lead_answered(rec):
    """Marks any linked SarvamCampaignLead as ANSWERED and updates campaign totals."""
    from conversations.models import SarvamCampaignLead
    c_lead = (
        SarvamCampaignLead.objects.filter(
            Q(stage_1_call=rec) | Q(stage_2_call=rec) | Q(stage_3_call=rec)
        )
        .select_related("campaign")
        .first()
    )
    if not c_lead:
        return

    changed = False
    if c_lead.stage_1_call_id == rec.id and c_lead.stage_1_status != "ANSWERED":
        c_lead.stage_1_status = "ANSWERED"
        c_lead.stage_2_status = "SKIPPED"
        c_lead.stage_3_status = "SKIPPED"
        c_lead.final_status = "ANSWERED"
        changed = True
    elif c_lead.stage_2_call_id == rec.id and c_lead.stage_2_status != "ANSWERED":
        c_lead.stage_2_status = "ANSWERED"
        c_lead.stage_3_status = "SKIPPED"
        c_lead.final_status = "ANSWERED"
        changed = True
    elif c_lead.stage_3_call_id == rec.id and c_lead.stage_3_status != "ANSWERED":
        c_lead.stage_3_status = "ANSWERED"
        c_lead.final_status = "ANSWERED"
        changed = True

    if changed:
        c_lead.save()
        camp = c_lead.campaign
        if camp:
            camp.stage_1_answered = camp.leads.filter(stage_1_status="ANSWERED").count()
            camp.stage_1_missed = camp.leads.filter(stage_1_status="MISSED").count()
            camp.stage_2_answered = camp.leads.filter(stage_2_status="ANSWERED").count()
            camp.stage_2_missed = camp.leads.filter(stage_2_status="MISSED").count()
            camp.stage_3_answered = camp.leads.filter(stage_3_status="ANSWERED").count()
            camp.stage_3_missed = camp.leads.filter(stage_3_status="MISSED").count()
            camp.answered_count = camp.leads.filter(final_status="ANSWERED").count()
            camp.missed_count = camp.leads.filter(final_status="MISSED_ALL_RETRIES").count()
            camp.save()


def reconcile_pending_sarvam_calls(lookback_minutes=60, min_age_seconds=45):
    """
    Reconciles unsettled SarvamCallRecords across all active SarvamAgents.
    Makes at most 1 Analytics API call per agent that has pending records.
    Returns number of records updated.
    """
    from conversations.models import SarvamCallRecord
    from conversations.services.kylas_sarvam_bridge import SarvamAgentService

    now = timezone.now()
    since_dt = now - timedelta(minutes=lookback_minutes)
    before_dt = now - timedelta(seconds=min_age_seconds)

    pending_qs = (
        SarvamCallRecord.objects.filter(
            sarvam_agent__isnull=False,
            sarvam_agent__is_active=True,
            created_at__range=(since_dt, before_dt),
        )
        .filter(
            Q(status__in=["DIALING", "PENDING", "IN_PROGRESS", "QUEUED", ""])
            | Q(status="NO_ANSWER", duration_seconds=0, campaign__isnull=False)
        )
        .select_related("sarvam_agent")
        .order_by("sarvam_agent_id", "-created_at")
    )

    records_by_agent = defaultdict(list)
    for rec in pending_qs:
        records_by_agent[rec.sarvam_agent_id].append(rec)

    if not records_by_agent:
        return 0

    updated_count = 0
    start_filter = (now - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")

    for _agent_id, recs in records_by_agent.items():
        agent = recs[0].sarvam_agent
        try:
            res = SarvamAgentService.list_interactions(
                start_datetime=start_filter,
                sarvam_agent=agent,
            )
            remote_items = res.get("items", []) if isinstance(res, dict) else []
        except Exception as err:
            logger.warning(f"⚠️ [SARVAM RECONCILER] list_interactions failed for '{agent.name}': {err}")
            remote_items = []

        for rec in recs:
            try:
                matched_item = _match_remote_item(rec, remote_items, SarvamCallRecord) if remote_items else None
                age_sec = (now - rec.created_at).total_seconds()

                if matched_item:
                    dur = float(matched_item.get("duration_in_seconds") or 0.0)
                    if dur > (rec.duration_seconds or 0.0):
                        rec.duration_seconds = dur
                    rec.interaction_id = matched_item.get("interaction_id") or rec.interaction_id
                    rec.audio_url = matched_item.get("audio_url") or rec.audio_url

                    conv_log = matched_item.get("conversation_log") or []
                    if conv_log and isinstance(conv_log, list) and not rec.transcript:
                        rec.transcript = "\n\n".join(
                            f"{m.get('role', 'Speaker').upper()}: {m.get('en_text') or m.get('text') or ''}"
                            for m in conv_log
                        )

                    agent_vars = matched_item.get("agent_variables", {}) or {}
                    call_sum = agent_vars.get("call_summary") or {}
                    if isinstance(call_sum, dict) and call_sum and (not rec.summary or not rec.summary.get("call_summary")):
                        merged_sum = dict(rec.summary) if isinstance(rec.summary, dict) else {}
                        merged_sum.update(call_sum)
                        rec.summary = merged_sum

                    remote_status = str(
                        matched_item.get("status")
                        or (call_sum.get("final_status") if isinstance(call_sum, dict) else "")
                        or ""
                    ).upper().strip()

                    has_tx = bool(rec.transcript and len(str(rec.transcript).strip()) > 2)
                    has_sum = isinstance(rec.summary, dict) and bool(
                        rec.summary.get("call_summary") or rec.summary.get("tags")
                    )

                    if rec.duration_seconds >= 2.0 or has_tx or has_sum or remote_status in ANSWERED_STATUSES:
                        rec.status = remote_status if remote_status in ANSWERED_STATUSES else "COMPLETED"
                        rec.save()
                        _sync_campaign_lead_answered(rec)
                        if has_tx and (not isinstance(rec.summary, dict) or not rec.summary.get("call_summary")):
                            try:
                                from conversations.services.call_summarizer import process_and_save_call_record_summary
                                process_and_save_call_record_summary(rec.id, async_mode=True)
                            except Exception:
                                pass
                        if has_tx:
                            try:
                                from resume_builder.services.pipeline import process_resume_for_call
                                process_resume_for_call(rec, async_mode=True)
                            except Exception:
                                pass
                        updated_count += 1
                    elif age_sec >= 180 and remote_status in CARRIER_MISSED_STATUSES:
                        rec.status = remote_status
                        rec.save(update_fields=["status", "interaction_id", "updated_at"])
                        updated_count += 1

                elif age_sec >= 180 and str(rec.status or "").upper() in {"DIALING", "PENDING", "IN_PROGRESS", "QUEUED", ""}:
                    rec.status = "NO_ANSWER"
                    rec.duration_seconds = 0.0
                    rec.save(update_fields=["status", "duration_seconds", "billed_seconds", "updated_at"])
                    updated_count += 1
            except Exception as rec_err:
                logger.warning(f"⚠️ [SARVAM RECONCILER] Error syncing CallRecord #{rec.id}: {rec_err}")

    return updated_count


def start_sarvam_call_reconciler(interval_seconds=90):
    """Starts the singleton background call reconciliation worker."""
    global _RECONCILER_STARTED
    with _RECONCILER_LOCK:
        if _RECONCILER_STARTED:
            return
        _RECONCILER_STARTED = True

    def _loop():
        # Initial delay so server boot finishes cleanly
        time.sleep(20)
        while True:
            close_old_connections()
            try:
                count = reconcile_pending_sarvam_calls()
                if count:
                    logger.info(f"🔄 [SARVAM RECONCILER]: Synced {count} pending call(s) from Sarvam Analytics API.")
            except Exception as err:
                logger.warning(f"⚠️ [SARVAM RECONCILER LOOP]: {err}")
            finally:
                close_old_connections()
            time.sleep(interval_seconds)

    t = threading.Thread(target=_loop, daemon=True, name="SarvamCallReconciler")
    t.start()
    logger.info("🔄 [SARVAM RECONCILER]: Background call reconciler started (every %ss).", interval_seconds)
