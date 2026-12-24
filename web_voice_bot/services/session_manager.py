import asyncio
import logging
from typing import Any, Optional

from asgiref.sync import sync_to_async
from django.utils import timezone

from web_voice_bot.models import WebVoiceMessage, WebVoiceSession

logger = logging.getLogger(__name__)


class WebVoiceSessionManager:
    """
    Tracks active in-memory WebSocket bridges by session_id and handles
    database persistence for WebVoiceSession and WebVoiceMessage.
    """

    def __init__(self):
        self._active_bridges: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    async def register_bridge(self, session_id: str, bridge: Any) -> None:
        async with self._lock:
            self._active_bridges[str(session_id)] = bridge

    async def unregister_bridge(self, session_id: str) -> None:
        async with self._lock:
            self._active_bridges.pop(str(session_id), None)

    async def get_bridge(self, session_id: str) -> Optional[Any]:
        async with self._lock:
            return self._active_bridges.get(str(session_id))

    async def active_count(self) -> int:
        async with self._lock:
            return len(self._active_bridges)

    @staticmethod
    @sync_to_async
    def get_session(session_id: str) -> Optional[WebVoiceSession]:
        try:
            return WebVoiceSession.objects.get(session_id=session_id)
        except (WebVoiceSession.DoesNotExist, ValueError):
            return None

    @staticmethod
    @sync_to_async
    def save_message(session_id: str, role: str, text: str, language: str = "") -> Optional[WebVoiceMessage]:
        clean_text = (text or "").strip()
        if not clean_text:
            return None
        session = WebVoiceSession.objects.filter(session_id=session_id).first()
        if not session:
            return None
        if language and not session.detected_language:
            session.detected_language = language[:50]
            session.save(update_fields=["detected_language"])
        return WebVoiceMessage.objects.create(
            session=session,
            role=role,
            text=clean_text,
            language=language[:50] if language else "",
        )

    @staticmethod
    @sync_to_async
    def finalize_session(session_id: str, status: str = "COMPLETED", error_message: str = "") -> Optional[WebVoiceSession]:
        session = WebVoiceSession.objects.filter(session_id=session_id).first()
        if not session:
            return None
        was_active = session.status == "ACTIVE"
        if was_active or status == "FAILED":
            session.mark_ended(status=status, error_message=error_message)
        elif not session.ended_at:
            session.ended_at = timezone.now()
            session.save(update_fields=["ended_at"])

        if status == "COMPLETED" and session.messages.exists() and not hasattr(session, "insight"):
            from .transcript_extractor import extract_session_insight_in_background
            extract_session_insight_in_background(str(session.session_id))
        return session


session_manager = WebVoiceSessionManager()
