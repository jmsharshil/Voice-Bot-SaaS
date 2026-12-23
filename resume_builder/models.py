from django.db import models


class AgentResumeConfig(models.Model):
    """
    Per-agent toggle for automatic Resume PDF generation from Sarvam CDR transcripts.
    Strictly isolated: only SarvamAgents with an active AgentResumeConfig will trigger
    resume extraction and PDF creation.
    """
    TEMPLATE_STYLE_CHOICES = [
        ("modern", "Modern Accent"),
        ("classic", "Classic Professional"),
    ]

    sarvam_agent = models.OneToOneField(
        "conversations.SarvamAgent",
        on_delete=models.CASCADE,
        related_name="resume_config",
        help_text="The Sarvam Voice Agent that collects candidate resume details",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Enable or disable automatic resume PDF generation for this agent",
    )
    min_transcript_chars = models.PositiveIntegerField(
        default=80,
        help_text="Minimum transcript length required before attempting resume extraction",
    )
    template_style = models.CharField(
        max_length=30,
        choices=TEMPLATE_STYLE_CHOICES,
        default="modern",
    )
    accent_color = models.CharField(
        max_length=20,
        default="#1e3a8a",
        help_text="Hex accent color used in the generated Resume PDF (e.g. #1e3a8a)",
    )
    auto_send_whatsapp = models.BooleanField(
        default=True,
        help_text="Automatically send the generated Resume PDF to the candidate via WhatsApp",
    )
    whatsapp_template_name = models.CharField(
        max_length=120,
        default="resume",
        help_text="Approved Meta WhatsApp template name with a DOCUMENT (PDF) header",
    )
    whatsapp_language_code = models.CharField(
        max_length=20,
        default="en",
        help_text="Exact Meta template language code (e.g. en, en_US)",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        status = "Active" if self.is_active else "Inactive"
        return f"{self.sarvam_agent.name} — Resume Builder [{status}]"

    class Meta:
        verbose_name = "Agent Resume Config"
        verbose_name_plural = "Agent Resume Configs"
        ordering = ["sarvam_agent__name"]


class GeneratedResume(models.Model):
    """
    Stores structured candidate resume details extracted from a Sarvam call
    along with the generated PDF file.
    """
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("READY", "Ready"),
        ("SKIPPED", "Skipped (Insufficient Info)"),
        ("FAILED", "Failed"),
    ]

    WHATSAPP_STATUS_CHOICES = [
        ("NOT_SENT", "Not Sent"),
        ("SENT", "Sent"),
        ("SKIPPED", "Skipped"),
        ("FAILED", "Failed"),
    ]

    call_record = models.OneToOneField(
        "conversations.SarvamCallRecord",
        on_delete=models.CASCADE,
        related_name="generated_resume",
        help_text="Sarvam call record from which this resume was generated",
    )
    sarvam_agent = models.ForeignKey(
        "conversations.SarvamAgent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="generated_resumes",
    )
    candidate_name = models.CharField(max_length=200, blank=True, default="")
    candidate_email = models.CharField(max_length=200, blank=True, default="")
    candidate_phone = models.CharField(max_length=50, blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PENDING",
        db_index=True,
    )
    structured_data = models.JSONField(default=dict, blank=True)
    pdf_file = models.FileField(upload_to="resumes/", null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    whatsapp_status = models.CharField(
        max_length=20,
        choices=WHATSAPP_STATUS_CHOICES,
        default="NOT_SENT",
        db_index=True,
    )
    whatsapp_sent_at = models.DateTimeField(null=True, blank=True)
    whatsapp_error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        label = self.candidate_name or self.candidate_phone or f"Call #{self.call_record_id}"
        return f"Resume: {label} [{self.status}]"

    class Meta:
        verbose_name = "Generated Resume"
        verbose_name_plural = "Generated Resumes"
        ordering = ["-created_at"]
