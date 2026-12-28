import base64
import json
from unittest.mock import AsyncMock, patch

from channels.testing import WebsocketCommunicator
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from voice_bot.asgi import application
from web_voice_bot.models import WebVoiceMessage, WebVoiceSession


class WebVoiceRestAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_session_lifecycle_and_transcript(self):
        # 1. Start session
        start_resp = self.client.post(
            "/api/web-voice/session/start/",
            {"agent_name": "GPT", "agent_version": "4", "language": "en"},
            format="json",
        )
        self.assertEqual(start_resp.status_code, 201)
        data = start_resp.json()
        self.assertEqual(data["status"], "success")
        sid = data["session_id"]
        self.assertIn(f"/ws/web-voice/{sid}/", data["websocket_url"])
        self.assertEqual(data["audio_config"], {"format": "pcm16", "sample_rate": 24000, "channels": 1})

        # 2. Save transcript messages
        session = WebVoiceSession.objects.get(session_id=sid)
        WebVoiceMessage.objects.create(session=session, role="user", text="Hello")
        WebVoiceMessage.objects.create(session=session, role="assistant", text="Hi! How can I help?")

        # 3. List sessions
        list_resp = self.client.get("/api/web-voice/sessions/")
        self.assertEqual(list_resp.status_code, 200)
        self.assertEqual(list_resp.json()["count"], 1)

        # 4. Detail & transcript endpoints
        detail_resp = self.client.get(f"/api/web-voice/session/{sid}/")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(len(detail_resp.json()["session"]["transcript"]), 2)

        tr_resp = self.client.get(f"/api/web-voice/session/{sid}/transcript/")
        self.assertEqual(tr_resp.status_code, 200)
        self.assertEqual(len(tr_resp.json()["transcript"]), 2)

        # 5. End session
        end_resp = self.client.post("/api/web-voice/session/end/", {"session_id": sid}, format="json")
        self.assertEqual(end_resp.status_code, 200)
        self.assertEqual(end_resp.json()["session"]["status"], "completed")

    def test_health_endpoint(self):
        resp = self.client.get("/api/web-voice/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("status", resp.json())


class WebVoiceWebSocketTests(TransactionTestCase):
    async def test_websocket_audio_and_transcript_flow(self):
        session = await WebVoiceSession.objects.acreate(agent_name="GPT", agent_version="4")
        sid = str(session.session_id)

        fake_bridge = AsyncMock()
        fake_bridge.start = AsyncMock()
        fake_bridge.append_audio = AsyncMock()
        fake_bridge.cancel_response = AsyncMock()
        fake_bridge.close = AsyncMock()

        captured_callback = {}

        def bridge_factory(*args, **kwargs):
            captured_callback["fn"] = kwargs["on_event"]
            return fake_bridge

        with patch("web_voice_bot.consumers.AzureVoiceLiveBridge", side_effect=bridge_factory):
            communicator = WebsocketCommunicator(application, f"/ws/web-voice/{sid}/")
            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            # Simulate Azure sending session.ready + audio.delta + transcript
            await captured_callback["fn"]({"type": "session.ready", "session_id": sid})
            ev1 = json.loads(await communicator.receive_from())
            self.assertEqual(ev1["type"], "session.ready")

            sample_b64 = base64.b64encode(b"\x01\x02\x03\x04").decode("ascii")
            await captured_callback["fn"]({"type": "audio.delta", "audio": sample_b64})
            ev2 = json.loads(await communicator.receive_from())
            self.assertEqual(ev2["type"], "audio.delta")
            self.assertEqual(ev2["audio"], sample_b64)

            await captured_callback["fn"]({"type": "transcript", "role": "assistant", "text": "Hello from Azure!"})
            ev3 = json.loads(await communicator.receive_from())
            self.assertEqual(ev3["type"], "transcript")
            self.assertEqual(ev3["text"], "Hello from Azure!")

            # Simulate React sending audio.append + playback.clear + session.end
            await communicator.send_to(text_data=json.dumps({"type": "audio.append", "audio": sample_b64}))
            await communicator.send_to(text_data=json.dumps({"type": "playback.clear"}))
            await communicator.send_to(text_data=json.dumps({"type": "session.end"}))

            ev4 = json.loads(await communicator.receive_from())
            self.assertEqual(ev4["type"], "session.end")

            await communicator.disconnect()

        fake_bridge.append_audio.assert_awaited_once_with(sample_b64)
        fake_bridge.cancel_response.assert_awaited_once()
        fake_bridge.close.assert_awaited()

        msg_count = await WebVoiceMessage.objects.filter(session__session_id=sid).acount()
        self.assertEqual(msg_count, 1)


class WellnessAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_checkin_summary_and_list_flow(self):
        # 1. Validation error when missing name or phone
        bad_reg = self.client.post("/api/members/register", {"name": "Only Name"}, format="json")
        self.assertEqual(bad_reg.status_code, 400)
        self.assertEqual(bad_reg.json()["error"], "Both name and phone are required")

        # 2. Register new senior
        reg = self.client.post(
            "/api/members/register",
            {"name": "Rajesh Kumar Kapoor", "phone": "516-555-0123"},
            format="json",
        )
        self.assertEqual(reg.status_code, 201)
        reg_data = reg.json()
        self.assertEqual(reg_data["status"], "Registered")
        member_id = reg_data["member"]["id"]
        self.assertTrue(member_id.startswith("AIA-"))

        # 3. Duplicate check-in on same day returns 200 alreadyCheckedInToday=True
        dup = self.client.post(
            "/api/checkins",
            {"name": "Rajesh Kumar Kapoor", "phone": "516-555-0123", "method": "qr_scan"},
            format="json",
        )
        self.assertEqual(dup.status_code, 200)
        self.assertTrue(dup.json()["alreadyCheckedInToday"])

        # 4. Walk-in check-in for new phone returns 201 alreadyCheckedInToday=False
        walkin = self.client.post(
            "/api/checkins",
            {"name": "Meera Deshmukh", "phone": "516-555-0142", "method": "qr_scan"},
            format="json",
        )
        self.assertEqual(walkin.status_code, 201)
        self.assertFalse(walkin.json()["alreadyCheckedInToday"])
        self.assertEqual(walkin.json()["status"], "Checked In")

        # 5. List members + search
        members_resp = self.client.get("/api/members?search=kapoor")
        self.assertEqual(members_resp.status_code, 200)
        self.assertEqual(len(members_resp.json()["members"]), 1)
        self.assertEqual(members_resp.json()["members"][0]["status"], "Checked In")

        # 6. Single member detail
        detail_resp = self.client.get(f"/api/members/{member_id}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["member"]["id"], member_id)

        # 7. List checkins + search
        chk_resp = self.client.get("/api/checkins?search=516-555-0142")
        self.assertEqual(chk_resp.status_code, 200)
        self.assertEqual(len(chk_resp.json()["checkIns"]), 1)

        # 8. Admin summary (no date -> all-time, with date -> that day)
        from django.utils import timezone as dj_tz
        today_str = dj_tz.localdate().isoformat()

        sum_all = self.client.get("/api/admin/summary")
        self.assertEqual(sum_all.status_code, 200)
        self.assertEqual(sum_all.json()["date"], "all")
        self.assertEqual(sum_all.json()["totalRegistrations"], 1)
        self.assertEqual(sum_all.json()["totalCheckIns"], 1)
        self.assertEqual(sum_all.json()["totalPresentToday"], 2)

        sum_today = self.client.get(f"/api/admin/summary?date={today_str}")
        self.assertEqual(sum_today.status_code, 200)
        self.assertEqual(sum_today.json()["date"], today_str)
        self.assertEqual(sum_today.json()["totalRegistrations"], 1)
        self.assertEqual(sum_today.json()["totalCheckIns"], 1)
        self.assertEqual(sum_today.json()["totalPresentToday"], 2)


class TranscriptExtractionTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_extract_session_details_and_insights_api(self):
        reg = self.client.post(
            "/api/members/register",
            {"name": "Rajesh Kapoor", "phone": "516-555-0123"},
            format="json",
        )
        member_id = reg.json()["member"]["id"]

        start = self.client.post(
            "/api/web-voice/session/start/",
            {"member_id": member_id},
            format="json",
        )
        sid = start.json()["session_id"]
        session = WebVoiceSession.objects.get(session_id=sid)
        WebVoiceMessage.objects.create(
            session=session,
            role="user",
            text="My name is Rajesh Kapoor, DOB 1958-05-14, address 42 Broadway Hicksville NY, email rajesh@example.com. Emergency contact Sunita Kapoor, Spouse, 516-555-0199. Doctor is Dr. Patel at Northwell 516-555-0110.",
        )

        mocked_json = json.dumps({
            "user_name": "Rajesh Kapoor",
            "address": "42 Broadway, Hicksville, NY",
            "phone": "516-555-0123",
            "dob": "1958-05-14",
            "email": "rajesh@example.com",
            "emergency_contact_name": "Sunita Kapoor",
            "emergency_relationship": "Spouse",
            "emergency_phone": "516-555-0199",
            "pcp_name": "Dr. Patel",
            "pcp_contact_info": "Northwell 516-555-0110",
            "outcome": "Completed",
            "summary": "Collected full participant, emergency contact, and PCP details.",
        })

        class _FakeMsg:
            content = mocked_json

        class _FakeChoice:
            message = _FakeMsg()

        class _FakeResp:
            choices = [_FakeChoice()]

        with patch("web_voice_bot.services.transcript_extractor._get_openai_client") as mock_client_fn:
            mock_client_fn.return_value.chat.completions.create.return_value = _FakeResp()
            ext_resp = self.client.post(f"/api/web-voice/session/{sid}/extract/")

        self.assertEqual(ext_resp.status_code, 200)
        details = ext_resp.json()["extractedDetails"]
        self.assertEqual(details["userName"], "Rajesh Kapoor")
        self.assertEqual(details["dob"], "1958-05-14")
        self.assertEqual(details["emergencyContactName"], "Sunita Kapoor")
        self.assertEqual(details["pcpName"], "Dr. Patel")
        self.assertEqual(details["outcome"], "Completed")

        ins_resp = self.client.get(f"/api/web-voice/insights/?member_id={member_id}&include_transcript=1")
        self.assertEqual(ins_resp.status_code, 200)
        self.assertEqual(ins_resp.json()["count"], 1)
        self.assertEqual(ins_resp.json()["sessions"][0]["memberId"], member_id)
        self.assertEqual(len(ins_resp.json()["sessions"][0]["transcript"]), 1)


