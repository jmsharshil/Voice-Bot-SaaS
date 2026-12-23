import asyncio
import base64
import contextlib
import logging
from typing import Awaitable, Callable, Optional

from azure.ai.voicelive.aio import VoiceLiveConnection, connect
from azure.ai.voicelive.models import (
    AudioInputTranscriptionOptions,
    InputAudioFormat,
    Modality,
    OutputAudioFormat,
    RequestSession,
    ServerEventType,
    ServerVad,
)

from .azure_auth import AzureVoiceLiveConfig, get_async_credential, get_voicelive_config

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict], Awaitable[None]]


class AzureVoiceLiveBridge:
    """
    Manages a single bidirectional streaming connection between a Django WebSocket
    consumer and an Azure AI Foundry Agent via Azure Voice Live.
    """

    def __init__(
        self,
        session_id: str,
        on_event: EventCallback,
        config: Optional[AzureVoiceLiveConfig] = None,
        agent_name: Optional[str] = None,
        agent_version: Optional[str] = None,
        language: Optional[str] = None,
    ):
        self.session_id = str(session_id)
        self.on_event = on_event
        self.config = config or get_voicelive_config()
        self.agent_name = agent_name or self.config.agent_name
        self.agent_version = agent_version or self.config.agent_version
        self.language = language or ""

        self._credential = None
        self._conn_cm = None
        self._conn: Optional[VoiceLiveConnection] = None
        self._recv_task: Optional[asyncio.Task] = None
        self._closed = False

    async def start(self) -> None:
        missing = self.config.missing_fields()
        if missing:
            raise ValueError(f"Azure Voice Live configuration incomplete. Missing: {', '.join(missing)}")

        self._credential = get_async_credential(self.config)
        connect_kwargs = {
            "credential": self._credential,
            "endpoint": self.config.voicelive_endpoint,
            "api_version": self.config.api_version,
            "project_name": self.config.project_name,
            "agent_name": self.agent_name,
        }
        if self.agent_version:
            connect_kwargs["agent_version"] = self.agent_version

        self._conn_cm = connect(**connect_kwargs)
        self._conn = await self._conn_cm.__aenter__()

        await self._configure_session()
        self._recv_task = asyncio.create_task(self._receive_loop())

    async def _configure_session(self) -> None:
        if not self._conn:
            return

        transcription_kwargs = {"model": "azure-speech"}
        if self.language:
            transcription_kwargs["language"] = self.language

        session_cfg = RequestSession(
            modalities=[Modality.TEXT, Modality.AUDIO],
            input_audio_format=InputAudioFormat.PCM16,
            output_audio_format=OutputAudioFormat.PCM16,
            input_audio_sampling_rate=24000,
            input_audio_transcription=AudioInputTranscriptionOptions(**transcription_kwargs),
            turn_detection=ServerVad(
                threshold=0.5,
                prefix_padding_ms=300,
                silence_duration_ms=500,
            ),
        )
        await self._conn.session.update(session=session_cfg)

    async def append_audio(self, base64_audio: str) -> None:
        if self._closed or not self._conn or not base64_audio:
            return
        await self._conn.input_audio_buffer.append(audio=base64_audio)

    async def cancel_response(self) -> None:
        """Cancels in-flight AI response & clears output buffer during user interruption."""
        if self._closed or not self._conn:
            return
        with contextlib.suppress(Exception):
            await self._conn.response.cancel()
        with contextlib.suppress(Exception):
            await self._conn.output_audio_buffer.clear()

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True

        if self._recv_task and not self._recv_task.done():
            self._recv_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._recv_task

        if self._conn_cm is not None:
            with contextlib.suppress(Exception):
                await self._conn_cm.__aexit__(None, None, None)
            self._conn_cm = None
            self._conn = None

        if self._credential is not None:
            with contextlib.suppress(Exception):
                await self._credential.close()
            self._credential = None

    async def _receive_loop(self) -> None:
        assert self._conn is not None
        try:
            async for event in self._conn:
                if self._closed:
                    break
                await self._handle_server_event(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Azure Voice Live receive loop error for session %s", self.session_id)
            await self.on_event({
                "type": "error",
                "code": "voicelive_stream_error",
                "message": str(exc),
            })

    async def _handle_server_event(self, event) -> None:
        ev_type = getattr(event, "type", None)

        if ev_type == ServerEventType.SESSION_CREATED:
            await self.on_event({"type": "session.ready", "session_id": self.session_id})

        elif ev_type == ServerEventType.INPUT_AUDIO_BUFFER_SPEECH_STARTED:
            await self.on_event({"type": "speech.started"})
            await self.on_event({"type": "playback.clear"})

        elif ev_type == ServerEventType.INPUT_AUDIO_BUFFER_SPEECH_STOPPED:
            await self.on_event({"type": "speech.stopped"})

        elif ev_type == ServerEventType.RESPONSE_CREATED:
            await self.on_event({"type": "response.started"})

        elif ev_type == ServerEventType.RESPONSE_AUDIO_DELTA:
            delta = getattr(event, "delta", None)
            if delta:
                if isinstance(delta, (bytes, bytearray)):
                    audio_b64 = base64.b64encode(delta).decode("ascii")
                else:
                    audio_b64 = str(delta)
                await self.on_event({"type": "audio.delta", "audio": audio_b64})

        elif ev_type == ServerEventType.RESPONSE_AUDIO_TRANSCRIPT_DONE:
            transcript = getattr(event, "transcript", "")
            if transcript:
                await self.on_event({
                    "type": "transcript",
                    "role": "assistant",
                    "text": transcript,
                })

        elif ev_type == ServerEventType.CONVERSATION_ITEM_INPUT_AUDIO_TRANSCRIPTION_COMPLETED:
            transcript = getattr(event, "transcript", "")
            if transcript:
                await self.on_event({
                    "type": "transcript",
                    "role": "user",
                    "text": transcript,
                })

        elif ev_type == ServerEventType.RESPONSE_DONE:
            await self.on_event({"type": "response.completed"})

        elif ev_type == ServerEventType.ERROR:
            err = getattr(event, "error", None)
            msg = getattr(err, "message", None) or str(err or "Unknown Azure Voice Live error")
            code = getattr(err, "code", None) or "azure_error"
            await self.on_event({
                "type": "error",
                "code": code,
                "message": msg,
            })
