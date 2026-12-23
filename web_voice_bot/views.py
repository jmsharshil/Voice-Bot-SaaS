from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import WebVoiceSession
from .services.azure_auth import get_voicelive_config, test_azure_auth


def _build_ws_url(request, session_id: str) -> str:
    scheme = "wss" if request.is_secure() else "ws"
    host = request.get_host()
    return f"{scheme}://{host}/ws/web-voice/{session_id}/"


def _serialize_session(session: WebVoiceSession, include_transcript: bool = False) -> dict:
    data = {
        "session_id": str(session.session_id),
        "user_id": session.user_id,
        "agent_name": session.agent_name,
        "agent_version": session.agent_version,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "duration": session.duration_seconds,
        "status": session.status.lower(),
        "detected_language": session.detected_language,
    }
    if include_transcript:
        data["transcript"] = [
            {
                "role": msg.role,
                "text": msg.text,
                "language": msg.language,
                "timestamp": msg.created_at.isoformat(),
            }
            for msg in session.messages.all()
        ]
    return data


def test_page(request):
    """Backend-served browser test client for Azure Voice Live."""
    return render(request, "web_voice_bot/test_client.html")


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Checks Azure Voice Live configuration and optionally tests Entra auth (?verify_auth=1)."""
    cfg = get_voicelive_config()
    missing = cfg.missing_fields()
    payload = {
        "status": "ok" if not missing else "misconfigured",
        "configured": len(missing) == 0,
        "missing_env_vars": missing,
        "agent_name": cfg.agent_name,
        "agent_version": cfg.agent_version,
        "project_name": cfg.project_name,
    }

    if request.query_params.get("verify_auth") == "1" and not missing:
        try:
            payload["azure_auth"] = test_azure_auth()
        except Exception as exc:
            payload["status"] = "auth_error"
            payload["azure_auth"] = {"authenticated": False, "error": str(exc)}
            return Response(payload, status=status.HTTP_502_BAD_GATEWAY)

    return Response(payload, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def start_session(request):
    """
    POST /api/web-voice/session/start/
    Creates a new WebVoiceSession and returns session_id, websocket_url, and audio_config.
    """
    cfg = get_voicelive_config()
    body = request.data if isinstance(request.data, dict) else {}

    agent_name = str(body.get("agent_name") or cfg.agent_name or "GPT").strip()
    agent_version = str(body.get("agent_version") or cfg.agent_version or "").strip()
    language = str(body.get("language") or "").strip()

    metadata = {}
    if language:
        metadata["language"] = language

    session = WebVoiceSession.objects.create(
        user=request.user if request.user.is_authenticated else None,
        agent_name=agent_name,
        agent_version=agent_version,
        detected_language=language,
        metadata=metadata,
    )

    sid = str(session.session_id)
    return Response(
        {
            "status": "success",
            "session_id": sid,
            "websocket_url": _build_ws_url(request, sid),
            "audio_config": {
                "format": "pcm16",
                "sample_rate": 24000,
                "channels": 1,
            },
        },
        status=status.HTTP_201_CREATED,
    )


@csrf_exempt
@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def end_session(request):
    """
    POST /api/web-voice/session/end/
    Marks an active session as completed.
    """
    body = request.data if isinstance(request.data, dict) else {}
    session_id = body.get("session_id")
    if not session_id:
        return Response(
            {"status": "error", "message": "session_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    session = get_object_or_404(WebVoiceSession, session_id=session_id)
    if session.status == "ACTIVE":
        session.mark_ended(status="COMPLETED")

    return Response(
        {"status": "success", "session": _serialize_session(session)},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def list_sessions(request):
    """
    GET /api/web-voice/sessions/
    Lists web voice sessions (supports optional ?status= and ?limit= filters).
    """
    qs = WebVoiceSession.objects.all()
    if request.user.is_authenticated and not request.user.is_staff:
        qs = qs.filter(user=request.user)

    status_filter = request.query_params.get("status")
    if status_filter:
        qs = qs.filter(status__iexact=status_filter.strip())

    try:
        limit = min(int(request.query_params.get("limit", 50)), 200)
    except ValueError:
        limit = 50

    sessions = qs[:limit]
    return Response(
        {
            "status": "success",
            "count": len(sessions),
            "sessions": [_serialize_session(s) for s in sessions],
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def session_detail(request, session_id):
    """
    GET /api/web-voice/session/<session_id>/
    """
    session = get_object_or_404(WebVoiceSession, session_id=session_id)
    return Response(
        {"status": "success", "session": _serialize_session(session, include_transcript=True)},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def session_transcript(request, session_id):
    """
    GET /api/web-voice/session/<session_id>/transcript/
    """
    session = get_object_or_404(WebVoiceSession, session_id=session_id)
    return Response(
        {
            "status": "success",
            "session_id": str(session.session_id),
            "agent_name": session.agent_name,
            "transcript": [
                {
                    "role": msg.role,
                    "text": msg.text,
                    "language": msg.language,
                    "timestamp": msg.created_at.isoformat(),
                }
                for msg in session.messages.all()
            ],
        },
        status=status.HTTP_200_OK,
    )
