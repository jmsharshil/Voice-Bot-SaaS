import tempfile
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from conversations.models import SarvamAgent, SarvamCallRecord
from resume_builder.models import AgentResumeConfig, GeneratedResume
from resume_builder.services.pdf_generator import generate_resume_pdf
from resume_builder.services.pipeline import process_resume_for_call


class ResumeBuilderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("admin", "admin@example.com", "pass1234")
        self.resume_agent = SarvamAgent.objects.create(
            name="Resume Agent",
            slug="resume-agent",
            org_id="org1",
            workspace_id="ws1",
            app_id="app1",
            api_key="key1",
            connection_id="conn1",
        )
        self.other_agent = SarvamAgent.objects.create(
            name="Other Agent",
            slug="other-agent",
            org_id="org2",
            workspace_id="ws2",
            app_id="app2",
            api_key="key2",
            connection_id="conn2",
        )
        AgentResumeConfig.objects.create(
            sarvam_agent=self.resume_agent,
            is_active=True,
            min_transcript_chars=20,
        )

    def test_pdf_generator_produces_valid_pdf_with_special_chars(self):
        sample = {
            "has_sufficient_data": True,
            "full_name": "Aarav Patel & Sons",
            "headline": "Backend Engineer (Python & Django)",
            "email": "aarav@example.com",
            "phone": "+91 98765 43210",
            "location": "Ahmedabad, India",
            "summary": "Experienced developer specializing in C++, Python <3.12>, and REST APIs.",
            "experience": [
                {
                    "role": "Software Engineer",
                    "company": "R&D Labs",
                    "duration": "2023 - Present",
                    "location": "Ahmedabad",
                    "highlights": ["Built voice automation pipelines", "Reduced latency by 40%"],
                }
            ],
            "education": [
                {"degree": "B.Tech Computer Engineering", "institution": "GTU", "year": "2023", "grade": "8.6 CGPA"}
            ],
            "skills": ["Python", "Django", "C++", "PostgreSQL"],
            "projects": [{"name": "VoiceBot", "description": "AI phone agent", "technologies": "Django, Azure"}],
            "certifications": ["Azure AI Fundamentals"],
            "languages": ["English", "Hindi", "Gujarati"],
        }
        pdf_bytes = generate_resume_pdf(sample)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_isolation_skips_non_configured_agent(self):
        other_call = SarvamCallRecord.objects.create(
            sarvam_agent=self.other_agent,
            phone_number="+919999999999",
            transcript="USER: My name is Test Candidate and I know Python and Django.",
        )
        process_resume_for_call(other_call, async_mode=False)
        self.assertFalse(GeneratedResume.objects.filter(call_record=other_call).exists())

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
        MEDIA_ROOT=tempfile.gettempdir(),
    )
    @patch("resume_builder.services.pipeline.extract_resume_data")
    def test_pipeline_generates_and_serves_pdf_for_configured_agent(self, mock_extract):
        mock_extract.return_value = {
            "has_sufficient_data": True,
            "full_name": "Priya Sharma",
            "headline": "Data Analyst",
            "email": "priya@example.com",
            "phone": "+919876500000",
            "location": "Surat",
            "linkedin": "",
            "portfolio": "",
            "summary": "Detail-oriented data analyst with SQL and Python skills.",
            "experience": [],
            "education": [{"degree": "B.Sc IT", "institution": "VNSGU", "year": "2024", "grade": "8.9"}],
            "skills": ["SQL", "Python", "Excel"],
            "projects": [],
            "certifications": [],
            "languages": ["English", "Hindi"],
        }
        call = SarvamCallRecord.objects.create(
            sarvam_agent=self.resume_agent,
            phone_number="+919876500000",
            transcript="AGENT: Tell me your details. USER: I am Priya Sharma, B.Sc IT from VNSGU 2024.",
        )
        process_resume_for_call(call, async_mode=False)

        resume = GeneratedResume.objects.get(call_record=call)
        self.assertEqual(resume.status, "READY")
        self.assertEqual(resume.candidate_name, "Priya Sharma")
        self.assertTrue(resume.pdf_file.name.endswith(".pdf"))

        self.client.force_login(self.user)
        resp = self.client.get(reverse("resume-download", kwargs={"call_record_id": call.id}))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
        MEDIA_ROOT=tempfile.gettempdir(),
    )
    @patch("resume_builder.services.pipeline.extract_resume_data")
    def test_cdr_payload_without_transcript_still_generates_resume(self, mock_extract):
        mock_extract.return_value = {
            "has_sufficient_data": True,
            "full_name": "Rohan Verma",
            "headline": "Python Developer",
            "email": "rohan@example.com",
            "phone": "+919876543210",
            "location": "Ahmedabad",
            "linkedin": "",
            "portfolio": "",
            "summary": "Python Developer with 2 years of Django experience.",
            "experience": [{"role": "Python Dev", "company": "TechCorp", "duration": "2 years", "location": "", "highlights": []}],
            "education": [{"degree": "BCA", "institution": "GU", "year": "2022", "grade": ""}],
            "skills": ["Python", "Django", "SQL"],
            "projects": [],
            "certifications": [],
            "languages": ["English", "Hindi"],
        }
        cdr_payload = {
            "candidate_name": "Rohan Verma",
            "preferred_language": "English",
            "mobile_number": "+919876543210",
            "email_address": "rohan@example.com",
            "current_city": "Ahmedabad",
            "education_details": "BCA from GU 2022",
            "work_experience_details": "2 years Python Developer at TechCorp",
            "skills": "Python, Django, SQL",
            "resume_completed": "true",
            "call_summary": "Candidate provided all resume details.",
            "app_id": "app1",
            "call_transcript": None,
        }
        call = SarvamCallRecord.objects.create(
            sarvam_agent=self.resume_agent,
            phone_number="+919876543210",
            transcript="",
        )
        process_resume_for_call(call, async_mode=False, cdr_payload=cdr_payload)

        resume = GeneratedResume.objects.get(call_record=call)
        self.assertEqual(resume.status, "READY")
        self.assertEqual(resume.candidate_name, "Rohan Verma")
        mock_extract.assert_called_once()

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        },
        MEDIA_ROOT=tempfile.gettempdir(),
    )
    @patch("resume_builder.services.whatsapp_sender.MetaWhatsAppClient")
    @patch("resume_builder.services.pipeline.extract_resume_data")
    def test_phase2_auto_sends_resume_on_whatsapp(self, mock_extract, mock_wa_cls):
        from whatsapp_automation.models import AgentWhatsAppConfig, WhatsAppMessageLog

        AgentWhatsAppConfig.objects.create(
            agent=self.resume_agent,
            phone_number_id="1234567890",
            access_token="test_token_123",
            is_active=True,
        )
        mock_extract.return_value = {
            "has_sufficient_data": True,
            "full_name": "Neha Joshi",
            "headline": "QA Engineer",
            "email": "neha@example.com",
            "phone": "9876543210",
            "location": "Vadodara",
            "linkedin": "",
            "portfolio": "",
            "summary": "QA Engineer with automation testing skills.",
            "experience": [],
            "education": [{"degree": "B.E. IT", "institution": "MSU", "year": "2023", "grade": ""}],
            "skills": ["Selenium", "Python"],
            "projects": [],
            "certifications": [],
            "languages": ["English"],
        }
        mock_client = mock_wa_cls.return_value
        mock_client.upload_media.return_value = {"success": True, "media_id": "media_999"}
        mock_client.send_template_message.return_value = {
            "success": True,
            "message_id": "wamid.abc123",
            "response": {"messages": [{"id": "wamid.abc123"}]},
            "payload_sent": {"type": "template"},
        }

        call = SarvamCallRecord.objects.create(
            sarvam_agent=self.resume_agent,
            phone_number="9876543210",
            transcript="AGENT: Details please. USER: I am Neha Joshi, QA Engineer in Vadodara.",
        )
        process_resume_for_call(call, async_mode=False)

        resume = GeneratedResume.objects.get(call_record=call)
        self.assertEqual(resume.status, "READY")
        self.assertEqual(resume.whatsapp_status, "SENT")
        mock_client.upload_media.assert_called_once()
        mock_client.send_template_message.assert_called_once()
        call_kwargs = mock_client.send_template_message.call_args.kwargs
        self.assertEqual(call_kwargs["template_name"], "resume")
        self.assertEqual(call_kwargs["language_code"], "en")
        self.assertEqual(call_kwargs["header_type"], "DOCUMENT")
        self.assertEqual(call_kwargs["header_media_id"], "media_999")
        self.assertEqual(call_kwargs["header_filename"], "Resume_Neha_Joshi.pdf")
        self.assertTrue(WhatsAppMessageLog.objects.filter(call_record=call, status="SENT").exists())


