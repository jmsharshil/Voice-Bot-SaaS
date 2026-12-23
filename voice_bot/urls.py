"""
URL configuration for voice_bot project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
# from django.contrib import admin
# from django.urls import path, include
# from django.views.generic import RedirectView
# from conversations.views import demo_page
# from conversations.views import call_analytics_page, lead_analysis_page, lead_analysis_data, lead_analysis_detail
# from chat_channels.whatsapp.webhook import whatsapp_webhook

# urlpatterns = [
#     path("admin/", admin.site.urls),
#     path("", RedirectView.as_view(url="/bot/dashboard/", permanent=False), name="home"),
#     path("voicebot/", demo_page, name="voicebot"),
#     path("navya-analytics/", call_analytics_page, name="navya-analytics"),
#     path("navya-analytics/lead-analysis/", lead_analysis_page, name="lead-analysis"),
#     path("navya-analytics/lead-analysis/data/", lead_analysis_data, name="lead-analysis-data"),
#     path("navya-analytics/lead-analysis/detail/<str:session_id>/", lead_analysis_detail, name="lead-analysis-detail"),
#     path("api/accounts/", include("accounts.urls")),
#     path("api/agents/", include("agents.urls")),
#     path("api/", include("conversations.urls")),
#     path("api/knowledge/", include("knowledge.urls")),
#     path("webhook/whatsapp/", whatsapp_webhook),
#     path('', include('assistant.urls')),
#     path('bot/', include('bot.urls')),
# ]




from django.contrib import admin
from django.urls import path, include, re_path
from django.views.generic import RedirectView
from conversations.views import demo_page, icemake_dashboard_page, icemake_v2_dashboard_page, sarvam_leads_page, sarvam_agent_demo_page, sarvam_agent_demo_trigger_call_api, sarvam_agent_demo_call_status_api, proxy_audio, icemake_webhook, icemake_v2_webhook
from conversations.views import call_analytics_page, lead_analysis_page, lead_analysis_data, lead_analysis_detail
from accounts.views import team_management_page, admin_management_page

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(url="/accounts/login/", permanent=False), name="home"),
    path("voicebot/", demo_page, name="voicebot"),
    path("demo/<slug:agent_slug>/", sarvam_agent_demo_page, name="sarvam-agent-demo-direct"),
    path("demo/<slug:agent_slug>/call/", sarvam_agent_demo_trigger_call_api, name="sarvam-agent-demo-call-direct"),
    path("demo/<slug:agent_slug>/status/<int:call_id>/", sarvam_agent_demo_call_status_api, name="sarvam-agent-demo-status-direct"),
    path("analytics/", call_analytics_page, name="navya-analytics"),
    path("dashboard/", lead_analysis_page, name="lead-analysis"),
    path("sarvam-leads/", sarvam_leads_page, name="sarvam-leads-root"),
    path("proxy-audio/", proxy_audio, name="proxy-audio"),
    path("icemake-dashboard/", icemake_dashboard_page, name="icemake-dashboard"),
    path("icemake-v2-dashboard/", icemake_v2_dashboard_page, name="icemake-v2-dashboard"),
    path("webhook/icemake/", icemake_webhook, name="icemake-webhook-root"),
    re_path(r"^webhook/icemake/?$", icemake_webhook),
    path("webhook/icemake-v2/", icemake_v2_webhook, name="icemake-v2-webhook-root"),
    re_path(r"^webhook/icemake-v2/?$", icemake_v2_webhook),
    path("team-management/", team_management_page, name="team-management-direct"),
    path("admin-management/", admin_management_page, name="admin-management-direct"),
    path("navya-analytics/lead-analysis/data/", lead_analysis_data, name="lead-analysis-data"),
    path("navya-analytics/lead-analysis/detail/<str:session_id>/", lead_analysis_detail, name="lead-analysis-detail"),
    path("accounts/", include("accounts.urls")),
    path("api/accounts/", include("accounts.urls")),
    path("api/agents/", include("agents.urls")),
    path("api/", include("web_voice_bot.wellness_urls")),
    path("api/", include("conversations.urls")),
    path("api/knowledge/", include("knowledge.urls")),
    # path("webhook/whatsapp/", whatsapp_webhook),
    path('', include('assistant.urls')),
    path('bot/', include('bot.urls')),
    path('whatsapp/', include('whatsapp_automation.urls')),
    path('api/whatsapp/', include('whatsapp_automation.urls')),
    path('api/sarvam-ivr/', include('sarvam_ivr_bridge.urls')),
    path('shreyas/', include('shreyas_portal.urls')),
    path('api/web-voice/', include('web_voice_bot.urls')),
    path('api/resume/', include('resume_builder.urls')),
]

from django.conf import settings
from conversations.views import ranged_media_serve

# Serve media files with HTTP 206 Byte Range support so HTML5 audio elements can stream complete recordings
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', ranged_media_serve),
]