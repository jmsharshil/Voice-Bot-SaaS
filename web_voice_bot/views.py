from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import WebVoiceSession, WebVoiceSessionInsight, WellnessMember
from .services.azure_auth import get_voicelive_config, test_azure_auth
from .services.transcript_extractor import extract_session_insight, extract_session_insight_in_background


def _build_ws_url(request, session_id: str) -> str:
    scheme = "wss" if request.is_secure() else "ws"
    host = request.get_host()
    return f"{scheme}://{host}/ws/web-voice/{session_id}/"


def _serialize_insight(insight: WebVoiceSessionInsight | None) -> dict | None:
    if not insight:
        return None
    return {
        "userName": insight.user_name,
        "address": insight.address,
        "phone": insight.phone,
        "dob": insight.dob,
        "email": insight.email,
        "emergencyContactName": insight.emergency_contact_name,
        "emergencyRelationship": insight.emergency_relationship,
        "emergencyPhone": insight.emergency_phone,
        "pcpName": insight.pcp_name,
        "pcpContactInfo": insight.pcp_contact_info,
        "outcome": insight.outcome,
        "summary": insight.summary,
        "extractedAt": insight.extracted_at.isoformat() if insight.extracted_at else None,
    }


def _serialize_session(session: WebVoiceSession, include_transcript: bool = False) -> dict:
    try:
        insight = session.insight
    except WebVoiceSessionInsight.DoesNotExist:
        insight = None

    data = {
        "session_id": str(session.session_id),
        "user_id": session.user_id,
        "memberId": session.member_id,
        "agent_name": session.agent_name,
        "agent_version": session.agent_version,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "duration": session.duration_seconds,
        "status": session.status.lower(),
        "detected_language": session.detected_language,
        "extractedDetails": _serialize_insight(insight),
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
    member_id = str(body.get("member_id") or body.get("memberId") or "").strip()

    member = WellnessMember.objects.filter(id=member_id).first() if member_id else None

    metadata = {}
    if language:
        metadata["language"] = language

    session = WebVoiceSession.objects.create(
        user=request.user if request.user.is_authenticated else None,
        member=member,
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
    if session.messages.exists() and not hasattr(session, "insight"):
        extract_session_insight_in_background(str(session.session_id))

    return Response(
        {"status": "success", "session": _serialize_session(session)},
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def list_sessions(request):
    """
    GET /api/web-voice/sessions/
    Lists web voice sessions (supports ?status=, ?member_id=, ?include_transcript=1, ?limit=).
    """
    qs = WebVoiceSession.objects.select_related("insight").prefetch_related("messages").all()
    if request.user.is_authenticated and not request.user.is_staff:
        qs = qs.filter(user=request.user)

    status_filter = request.query_params.get("status")
    if status_filter:
        qs = qs.filter(status__iexact=status_filter.strip())

    member_id = request.query_params.get("member_id") or request.query_params.get("memberId")
    if member_id:
        qs = qs.filter(member_id=member_id.strip())

    include_transcript = request.query_params.get("include_transcript") in ("1", "true", "True")

    try:
        limit = min(int(request.query_params.get("limit", 50)), 200)
    except ValueError:
        limit = 50

    sessions = qs[:limit]
    return Response(
        {
            "status": "success",
            "count": len(sessions),
            "sessions": [_serialize_session(s, include_transcript=include_transcript) for s in sessions],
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


@csrf_exempt
@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def extract_session_details(request, session_id):
    """
    POST /api/web-voice/session/<session_id>/extract/
    Runs AI extraction on the session transcript and returns structured participant details + outcome.
    """
    session = get_object_or_404(WebVoiceSession, session_id=session_id)
    try:
        insight = extract_session_insight(str(session.session_id))
    except Exception as exc:
        return Response(
            {"status": "error", "message": str(exc)},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    session.refresh_from_db()
    return Response(
        {
            "status": "success",
            "session": _serialize_session(session, include_transcript=True),
            "extractedDetails": _serialize_insight(insight),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def dashboard_insights(request):
    """
    GET /api/web-voice/insights/
    Admin dashboard endpoint returning per-session extracted details, outcomes, and optional transcripts.
    Supports ?search=, ?outcome=, ?member_id=, ?include_transcript=1.
    """
    qs = WebVoiceSession.objects.select_related("insight", "member").prefetch_related("messages").all()

    member_id = (request.query_params.get("member_id") or request.query_params.get("memberId") or "").strip()
    if member_id:
        qs = qs.filter(member_id=member_id)

    outcome = (request.query_params.get("outcome") or "").strip()
    if outcome:
        qs = qs.filter(insight__outcome__iexact=outcome)

    search = (request.query_params.get("search") or "").strip()
    if search:
        qs = qs.filter(
            Q(insight__user_name__icontains=search)
            | Q(insight__phone__icontains=search)
            | Q(insight__email__icontains=search)
            | Q(member_id__icontains=search)
        )

    include_transcript = request.query_params.get("include_transcript") in ("1", "true", "True")

    try:
        limit = min(int(request.query_params.get("limit", 50)), 200)
    except ValueError:
        limit = 50

    sessions = qs[:limit]
    return Response(
        {
            "status": "success",
            "count": len(sessions),
            "sessions": [_serialize_session(s, include_transcript=include_transcript) for s in sessions],
        },
        status=status.HTTP_200_OK,
    )
