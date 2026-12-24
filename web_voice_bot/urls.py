from django.urls import path
from . import views

urlpatterns = [
    path("test/", views.test_page, name="web-voice-test"),
    path("health/", views.health_check, name="web-voice-health"),
    path("session/start/", views.start_session, name="web-voice-session-start"),
    path("session/end/", views.end_session, name="web-voice-session-end"),
    path("sessions/", views.list_sessions, name="web-voice-sessions"),
    path("insights/", views.dashboard_insights, name="web-voice-insights"),
    path("session/<uuid:session_id>/", views.session_detail, name="web-voice-session-detail"),
    path("session/<uuid:session_id>/transcript/", views.session_transcript, name="web-voice-session-transcript"),
    path("session/<uuid:session_id>/extract/", views.extract_session_details, name="web-voice-session-extract"),
]
