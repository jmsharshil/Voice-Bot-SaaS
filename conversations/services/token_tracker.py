"""
AI Token Usage Tracker Service
==============================
Non-blocking, crash-proof token usage logger and daily aggregator for Azure OpenAI calls.
"""

import logging
from datetime import timedelta
from django.db.models import Count, Sum
from django.utils import timezone

logger = logging.getLogger(__name__)


def record_ai_token_usage(
    feature: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = None,
    model_name: str = "",
    agent_name: str = "",
):
    """
    Safely persists a single AI LLM call's token usage to AITokenUsageLog.
    Never raises exceptions so it cannot disrupt live voice/chat/summarizer flows.
    """
    try:
        p_tok = max(0, int(prompt_tokens or 0))
        c_tok = max(0, int(completion_tokens or 0))
        t_tok = max(0, int(total_tokens)) if total_tokens is not None else (p_tok + c_tok)
        if p_tok == 0 and c_tok == 0 and t_tok == 0:
            return None

        from django.conf import settings
        from conversations.models import AITokenUsageLog

        local_today = timezone.localdate()
        resolved_model = str(model_name or getattr(settings, "AZURE_OPENAI_DEPLOYMENT", "") or "gpt-4.1-mini").strip()

        return AITokenUsageLog.objects.create(
            usage_date=local_today,
            feature=str(feature or "General AI")[:80],
            model_name=resolved_model[:80],
            agent_name=str(agent_name or "")[:120],
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=t_tok,
        )
    except Exception as err:
        logger.warning(f"⚠️ [AI TOKEN TRACKER]: Could not log token usage: {err}")
        return None


def get_daily_ai_token_usage(days: int = 30, target_date=None):
    """
    Returns today's summary, overall totals, day-by-day aggregated breakdown,
    and recent detailed call logs.
    """
    from conversations.models import AITokenUsageLog

    today = timezone.localdate()
    qs = AITokenUsageLog.objects.all()

    if target_date:
        filtered_qs = qs.filter(usage_date=target_date)
    else:
        since_date = today - timedelta(days=max(1, int(days or 30)) - 1)
        filtered_qs = qs.filter(usage_date__gte=since_date)

    today_agg = qs.filter(usage_date=today).aggregate(
        prompt_tokens=Sum("prompt_tokens"),
        completion_tokens=Sum("completion_tokens"),
        total_tokens=Sum("total_tokens"),
        calls=Count("id"),
    )
    overall_agg = filtered_qs.aggregate(
        prompt_tokens=Sum("prompt_tokens"),
        completion_tokens=Sum("completion_tokens"),
        total_tokens=Sum("total_tokens"),
        calls=Count("id"),
    )

    daily_rows = list(
        filtered_qs.values("usage_date")
        .annotate(
            prompt_tokens=Sum("prompt_tokens"),
            completion_tokens=Sum("completion_tokens"),
            total_tokens=Sum("total_tokens"),
            calls=Count("id"),
        )
        .order_by("-usage_date")
    )

    daily_summary = [
        {
            "date": row["usage_date"].strftime("%Y-%m-%d"),
            "date_display": row["usage_date"].strftime("%d %b %Y"),
            "prompt_tokens": row["prompt_tokens"] or 0,
            "completion_tokens": row["completion_tokens"] or 0,
            "total_tokens": row["total_tokens"] or 0,
            "calls": row["calls"] or 0,
        }
        for row in daily_rows
    ]

    recent_logs = []
    for log in filtered_qs.order_by("-created_at", "-id")[:100]:
        local_dt = timezone.localtime(log.created_at) if log.created_at else None
        recent_logs.append({
            "id": log.id,
            "date_display": log.usage_date.strftime("%d %b %Y") if log.usage_date else "",
            "time_display": local_dt.strftime("%I:%M %p") if local_dt else "",
            "feature": log.feature,
            "model_name": log.model_name,
            "agent_name": log.agent_name or "—",
            "prompt_tokens": log.prompt_tokens,
            "completion_tokens": log.completion_tokens,
            "total_tokens": log.total_tokens,
        })

    return {
        "today": {
            "date": today.strftime("%d %b %Y"),
            "prompt_tokens": today_agg["prompt_tokens"] or 0,
            "completion_tokens": today_agg["completion_tokens"] or 0,
            "total_tokens": today_agg["total_tokens"] or 0,
            "calls": today_agg["calls"] or 0,
        },
        "period_totals": {
            "days": days,
            "prompt_tokens": overall_agg["prompt_tokens"] or 0,
            "completion_tokens": overall_agg["completion_tokens"] or 0,
            "total_tokens": overall_agg["total_tokens"] or 0,
            "calls": overall_agg["calls"] or 0,
        },
        "daily_summary": daily_summary,
        "recent_logs": recent_logs,
    }
