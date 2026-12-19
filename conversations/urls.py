from .views import (
    ChatAPIView, DemoChatAPIView, demo_page,
    get_conversations, get_conversation_messages, get_campaign_lead_conversation,
    call_analytics_page, call_analytics_data, call_analytics_session,
    call_analytics_per_bot,
    lead_analysis_page, lead_analysis_data, lead_analysis_detail, update_lead_level,
    telecom_cdr_webhook, telecom_cdr_list, icemake_webhook, icemake_v2_webhook, kylas_webhook, sarvam_cdr_webhook,
    minutes_usage_api,
    icemake_dashboard_page, icemake_dashboard_data,
    icemake_v2_dashboard_page, icemake_v2_dashboard_data,
    proxy_audio,
    sarvam_leads_page, sarvam_leads_data, sarvam_leads_export_api, sarvam_transcript_detail, sarvam_trigger_call_api, sarvam_sync_from_api,
    sarvam_update_lead_stage_api, sarvam_schedule_callback_api, sarvam_callbacks_list_api,
    public_trigger_sarvam_call_api, public_list_sarvam_agents_api,
    sarvam_upload_campaign_api, sarvam_sample_template_api,
    sarvam_user_agents_api, sarvam_campaigns_list_api, sarvam_campaign_detail_api,
    sarvam_campaign_export_full_api, sarvam_campaign_export_missed_api, sarvam_campaign_cancel_api,
    sarvam_agent_minutes_status_api, sarvam_adjust_agent_minutes_api, sarvam_agent_minute_history_api, sarvam_ai_token_usage_api, sarvam_toggle_agent_active_api,
    sarvam_admin_all_campaigns_api, sarvam_admin_campaign_action_api,
    system_maintenance_enable_api, system_maintenance_disable_api, system_maintenance_status_api,
    sarvam_agent_demo_page, sarvam_agent_demo_trigger_call_api, sarvam_agent_demo_call_status_api,
    dashboard_ai_copilot_api,
    daily_summary_config_api, daily_summary_send_test_api,
)
from .incoming_webhooks import (
    incoming_trigger_webhook,
    kylas_webhook_audit_api,
    kylas_webhook_audit_export_api,
    kylas_webhook_reconcile_api,
)
from .tata_webhooks import tata_smartflo_call_start_webhook
from .react_api import react_trigger_call_api
from django.urls import path, re_path

urlpatterns = [
    # ── TATA SMARTFLO INBOUND CALL-START WEBHOOK ENDPOINTS ────────────
    path("webhook/tata/call-start/", tata_smartflo_call_start_webhook, name="tata-call-start-default"),
    path("webhook/tata/call-start/<slug:agent_slug>/", tata_smartflo_call_start_webhook, name="tata-call-start-slug"),
    path("api/webhook/tata/call-start/", tata_smartflo_call_start_webhook),
    path("api/webhook/tata/call-start/<slug:agent_slug>/", tata_smartflo_call_start_webhook),
    # ── INBOUND EXTERNAL WEBHOOK TRIGGER ENDPOINTS ────────────────────
    path("webhook/trigger-call/", incoming_trigger_webhook, name="incoming-trigger-webhook-default"),
    path("webhook/trigger-call/<slug:agent_slug>/", incoming_trigger_webhook, name="incoming-trigger-webhook-slug"),
    path("webhook/trigger-call/agent/<int:agent_id>/", incoming_trigger_webhook, name="incoming-trigger-webhook-id"),
    path("api/webhook/trigger-call/", incoming_trigger_webhook),
    path("api/webhook/trigger-call/<slug:agent_slug>/", incoming_trigger_webhook),
    path("api/webhook/trigger-call/agent/<int:agent_id>/", incoming_trigger_webhook),

    # ── KYLAS WEBHOOK AUDIT, CLIENT PROOF EXPORT & RECONCILIATION APIs ─
    path("kylas/webhook-audit/", kylas_webhook_audit_api, name="kylas-webhook-audit"),
    path("kylas/webhook-audit/export/", kylas_webhook_audit_export_api, name="kylas-webhook-audit-export"),
    path("kylas/webhook-audit/reconcile/", kylas_webhook_reconcile_api, name="kylas-webhook-reconcile"),
    path("api/kylas/webhook-audit/", kylas_webhook_audit_api),
    path("api/kylas/webhook-audit/export/", kylas_webhook_audit_export_api),
    path("api/kylas/webhook-audit/reconcile/", kylas_webhook_reconcile_api),

    # ── DEDICATED REACT OUTBOUND CALL TRIGGER API ─────────────────────
    path("sarvam/react-trigger-call/", react_trigger_call_api, name="react-trigger-call-default"),
    path("sarvam/react-trigger-call/<slug:agent_slug>/", react_trigger_call_api, name="react-trigger-call-slug"),
    path("api/sarvam/react-trigger-call/", react_trigger_call_api),
    path("api/sarvam/react-trigger-call/<slug:agent_slug>/", react_trigger_call_api),

    # ── PUBLIC REST API FOR REACT FRONTEND INTEGRATION ────────────────
    path("v1/trigger-call/", public_trigger_sarvam_call_api, name="api-v1-trigger-call"),
    path("v1/agents/", public_list_sarvam_agents_api, name="api-v1-list-agents"),
    path("api/v1/trigger-call/", public_trigger_sarvam_call_api),
    path("api/v1/agents/", public_list_sarvam_agents_api),
    path("sarvam/public/trigger-call/", public_trigger_sarvam_call_api, name="sarvam-public-trigger-call"),
    path("sarvam/public/agents/", public_list_sarvam_agents_api, name="sarvam-public-agents"),
    path("sarvam/<slug:agent_slug>/public-call/", public_trigger_sarvam_call_api, name="sarvam-agent-public-call"),
    path("sarvam/agent/<int:agent_id>/public-call/", public_trigger_sarvam_call_api, name="sarvam-agent-id-public-call"),
    path("agents/<uuid:agent_id>/chat/", ChatAPIView.as_view()),
    path("demo/chat/", DemoChatAPIView.as_view()),
    path("", demo_page, name="demo-page"),
    path("conversations/", get_conversations),
    path("conversations/campaign-lead/", get_campaign_lead_conversation),
    path("conversations/<str:session_id>/", get_conversation_messages),

    # Call Analytics Dashboard
    path("call-analytics/", call_analytics_page, name="call-analytics"),
    path("call-analytics/data/", call_analytics_data),
    path("call-analytics/per-bot/", call_analytics_per_bot),
    path("call-analytics/session/<str:session_id>/", call_analytics_session),

    # Lead Analysis Dashboard + API
    path("lead-analysis/", lead_analysis_page, name="lead-analysis"),
    path("lead-analysis/data/", lead_analysis_data),
    path("lead-analysis/detail/<str:session_id>/", lead_analysis_detail),
    path("lead-analysis/update-level/<str:session_id>/", update_lead_level),

    # Sarvam AI Agent Leads Dashboard — Default (backward-compatible, uses first active SarvamAgent)
    path("sarvam/leads/", sarvam_leads_page, name="sarvam-leads"),
    path("sarvam/leads/data/", sarvam_leads_data),
    path("sarvam/leads/export/", sarvam_leads_export_api, name="sarvam-leads-export"),
    path("sarvam/leads/call/", sarvam_trigger_call_api),
    path("sarvam/leads/sync/", sarvam_sync_from_api),
    path("sarvam/leads/callbacks/", sarvam_callbacks_list_api, name="sarvam-callbacks-list"),
    path("sarvam/leads/<path:interaction_id>/update-stage/", sarvam_update_lead_stage_api, name="sarvam-lead-update-stage"),
    path("sarvam/leads/<path:interaction_id>/callback/", sarvam_schedule_callback_api, name="sarvam-lead-callback"),
    path("sarvam/leads/upload-campaign/", sarvam_upload_campaign_api, name="sarvam-upload-campaign"),
    path("sarvam/leads/sample-template/", sarvam_sample_template_api, name="sarvam-sample-template"),
    path("sarvam/leads/transcript/<path:interaction_id>/", sarvam_transcript_detail),

    # Sarvam User Agents & Multi-Agent Switcher API
    path("sarvam/agents/", sarvam_user_agents_api, name="sarvam-user-agents"),

    # Sarvam 3-Stage Campaigns APIs & Excel Downloads
    path("sarvam/campaigns/list/", sarvam_campaigns_list_api, name="sarvam-campaigns-list"),
    path("sarvam/<slug:agent_slug>/campaigns/list/", sarvam_campaigns_list_api, name="sarvam-agent-campaigns-list"),
    path("sarvam/campaigns/<int:campaign_id>/detail/", sarvam_campaign_detail_api, name="sarvam-campaign-detail"),
    path("sarvam/campaigns/<int:campaign_id>/export-full/", sarvam_campaign_export_full_api, name="sarvam-campaign-export-full"),
    path("sarvam/campaigns/<int:campaign_id>/export-missed/", sarvam_campaign_export_missed_api, name="sarvam-campaign-export-missed"),
    path("sarvam/campaigns/<int:campaign_id>/cancel/", sarvam_campaign_cancel_api, name="sarvam-campaign-cancel"),

    # Superadmin System-Wide Global Campaigns Monitoring & Controls
    path("sarvam/admin/campaigns/", sarvam_admin_all_campaigns_api, name="sarvam-admin-all-campaigns"),
    path("sarvam/admin/campaigns/<int:campaign_id>/action/", sarvam_admin_campaign_action_api, name="sarvam-admin-campaign-action"),

    # Sarvam AI Agent Leads Dashboard — Per-Agent (each slug gets its own dashboard)
    path("sarvam/<slug:agent_slug>/leads/", sarvam_leads_page, name="sarvam-agent-leads"),
    path("sarvam/<slug:agent_slug>/leads/data/", sarvam_leads_data, name="sarvam-agent-leads-data"),
    path("sarvam/<slug:agent_slug>/leads/export/", sarvam_leads_export_api, name="sarvam-agent-leads-export"),
    path("sarvam/<slug:agent_slug>/leads/call/", sarvam_trigger_call_api, name="sarvam-agent-trigger-call"),
    path("sarvam/<slug:agent_slug>/leads/sync/", sarvam_sync_from_api, name="sarvam-agent-sync"),
    path("sarvam/<slug:agent_slug>/leads/callbacks/", sarvam_callbacks_list_api, name="sarvam-agent-callbacks-list"),
    path("sarvam/<slug:agent_slug>/leads/<path:interaction_id>/update-stage/", sarvam_update_lead_stage_api, name="sarvam-agent-lead-update-stage"),
    path("sarvam/<slug:agent_slug>/leads/<path:interaction_id>/callback/", sarvam_schedule_callback_api, name="sarvam-agent-lead-callback"),
    path("sarvam/<slug:agent_slug>/leads/upload-campaign/", sarvam_upload_campaign_api, name="sarvam-agent-upload-campaign"),
    path("sarvam/<slug:agent_slug>/leads/transcript/<path:interaction_id>/", sarvam_transcript_detail, name="sarvam-agent-transcript"),

    # Dedicated Public Client Demo Link & Public Call Trigger API (Per Agent)
    path("demo/<slug:agent_slug>/", sarvam_agent_demo_page, name="sarvam-agent-demo"),
    path("demo/<slug:agent_slug>/call/", sarvam_agent_demo_trigger_call_api, name="sarvam-agent-demo-call"),
    path("demo/<slug:agent_slug>/status/<int:call_id>/", sarvam_agent_demo_call_status_api, name="sarvam-agent-demo-status"),
    path("api/demo/<slug:agent_slug>/call/", sarvam_agent_demo_trigger_call_api, name="api-sarvam-agent-demo-call"),
    path("api/demo/<slug:agent_slug>/status/<int:call_id>/", sarvam_agent_demo_call_status_api, name="api-sarvam-agent-demo-status"),


    # Ice Make Support Dashboard (V1 & V2)
    path("icemake-dashboard/", icemake_dashboard_page, name="icemake-dashboard"),
    path("icemake-dashboard/data/", icemake_dashboard_data, name="icemake-dashboard-data"),
    path("icemake-v2-dashboard/", icemake_v2_dashboard_page, name="icemake-v2-dashboard"),
    path("icemake-v2-dashboard/data/", icemake_v2_dashboard_data, name="icemake-v2-dashboard-data"),
    path("proxy-audio/", proxy_audio, name="proxy-audio"),

    # Telecom CDR, Ice Make, Kylas & Sarvam Webhooks
    path("webhook/cdr/", telecom_cdr_webhook),
    path("webhook/icemake/", icemake_webhook),
    re_path(r"^webhook/icemake/?$", icemake_webhook),
    path("webhook/icemake-v2/", icemake_v2_webhook, name="icemake-v2-webhook"),
    re_path(r"^webhook/icemake-v2/?$", icemake_v2_webhook),
    path("webhook/kylas/", kylas_webhook),
    path("webhook/sarvam/cdr/", sarvam_cdr_webhook),
    re_path(r"^webhook/sarvam/cdr/?.*$", sarvam_cdr_webhook),
    path("cdr/list/", telecom_cdr_list),

    # Minutes Usage & Quota
    path("minutes-usage/", minutes_usage_api),
    path("sarvam/minutes/", sarvam_agent_minutes_status_api, name="sarvam-minutes-status"),
    path("sarvam/<slug:agent_slug>/minutes/", sarvam_agent_minutes_status_api, name="sarvam-agent-minutes-status"),
    path("sarvam/adjust-minutes/", sarvam_adjust_agent_minutes_api, name="sarvam-adjust-minutes"),
    path("sarvam/<slug:agent_slug>/adjust-minutes/", sarvam_adjust_agent_minutes_api, name="sarvam-agent-adjust-minutes"),
    path("sarvam/<slug:agent_slug>/minutes-history/", sarvam_agent_minute_history_api, name="sarvam-agent-minutes-history"),
    path("sarvam/agents/<int:agent_id>/minutes-history/", sarvam_agent_minute_history_api, name="sarvam-agent-id-minutes-history"),
    path("sarvam/ai-token-usage/", sarvam_ai_token_usage_api, name="sarvam-ai-token-usage"),

    # Sarvam Agent Toggle Active Status
    path("sarvam/agents/<int:agent_id>/toggle/", sarvam_toggle_agent_active_api, name="sarvam-agent-toggle-id"),
    path("sarvam/<slug:agent_slug>/toggle/", sarvam_toggle_agent_active_api, name="sarvam-agent-toggle-slug"),

    # Production Maintenance System Control APIs (Postman Controlled)
    path("system/maintenance/enable/", system_maintenance_enable_api, name="system-maintenance-enable"),
    path("system/maintenance/disable/", system_maintenance_disable_api, name="system-maintenance-disable"),
    path("system/maintenance/status/", system_maintenance_status_api, name="system-maintenance-status"),
    path("api/system/maintenance/enable/", system_maintenance_enable_api),
    path("api/system/maintenance/disable/", system_maintenance_disable_api),
    path("api/system/maintenance/status/", system_maintenance_status_api),

    # Dashboard AI Intelligence Copilot
    path("api/dashboard/ai-copilot/", dashboard_ai_copilot_api, name="dashboard-ai-copilot"),
    path("dashboard/ai-copilot/", dashboard_ai_copilot_api),

    # Daily Campaign Summary Email APIs
    path("api/sarvam/daily-summary/config/", daily_summary_config_api, name="daily-summary-config"),
    path("api/sarvam/daily-summary/test-send/", daily_summary_send_test_api, name="daily-summary-test-send"),
    path("sarvam/daily-summary/config/", daily_summary_config_api),
    path("sarvam/daily-summary/test-send/", daily_summary_send_test_api),
]
