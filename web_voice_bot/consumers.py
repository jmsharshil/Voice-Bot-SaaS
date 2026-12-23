import json
import logging

from channels.generic.websocket import AsyncWebsocketConsumer

from .services.session_manager import session_manager
from .services.voice_live import AzureVoiceLiveBridge

logger = logging.getLogger(__name__)


class WebVoiceConsumer(AsyncWebsocketConsumer):
    """
    Isolated WebSocket consumer for React <-> Azure Voice Live bidirectional audio streaming.
    Endpoint: ws/web-voice/<session_id>/
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session_id = None
        self.bridge = None
        self._closing = False

    async def connect(self):
        self.session_id = self.scope["url_route"]["kwargs"].get("session_id")
        session = await session_manager.get_session(self.session_id)

        if not session:
            await self.close(code=4404)
            return

        if session.status != "ACTIVE":
            await self.close(code=4400)
            return

        await self.accept()

        language = ""
        if isinstance(session.metadata, dict):
            language = session.metadata.get("language", "") or ""

        self.bridge = AzureVoiceLiveBridge(
            session_id=self.session_id,
            on_event=self._handle_azure_event,
            agent_name=session.agent_name or None,
            agent_version=session.agent_version or None,
            language=language or None,
        )

        try:
            await self.bridge.start()
            await session_manager.register_bridge(self.session_id, self.bridge)
        except Exception as exc:
            logger.exception("Failed to start Azure Voice Live bridge for %s", self.session_id)
            await self._send_json({
                "type": "error",
                "code": "azure_connection_failed",
                "message": str(exc),
            })
            await session_manager.finalize_session(
                self.session_id,
                status="FAILED",
                error_message=str(exc),
            )
            await self.close(code=4500)

    async def disconnect(self, close_code):
        if self._closing:
            return
        self._closing = True

        if self.session_id:
            await session_manager.unregister_bridge(self.session_id)

        if self.bridge:
            await self.bridge.close()
            self.bridge = None

        if self.session_id:
            await session_manager.finalize_session(self.session_id, status="COMPLETED")

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data or not self.bridge:
            return

        try:
            payload = json.loads(text_data)
        except json.JSONDecodeError:
            await self._send_json({
                "type": "error",
                "code": "invalid_json",
                "message": "WebSocket payload must be valid JSON.",
            })
            return

        event_type = payload.get("type")

        if event_type == "audio.append":
            audio_b64 = payload.get("audio")
            if audio_b64:
                await self.bridge.append_audio(audio_b64)

        elif event_type in ("playback.clear", "response.cancel"):
            await self.bridge.cancel_response()

        elif event_type == "session.end":
            await self._send_json({"type": "session.end", "session_id": self.session_id})
            await self.close(code=1000)

        else:
            await self._send_json({
                "type": "error",
                "code": "unsupported_event",
                "message": f"Unsupported event type: {event_type}",
            })

    async def _handle_azure_event(self, event: dict):
        ev_type = event.get("type")

        if ev_type == "transcript":
            await session_manager.save_message(
                session_id=self.session_id,
                role=event.get("role", "assistant"),
                text=event.get("text", ""),
            )

        await self._send_json(event)

    async def _send_json(self, data: dict):
        if not self._closing:
            await self.send(text_data=json.dumps(data))
