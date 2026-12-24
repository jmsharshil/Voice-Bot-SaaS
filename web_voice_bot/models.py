import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class WebVoiceSession(models.Model):
    """Stores a single web-based Azure Voice Live conversation session."""

    STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("COMPLETED", "Completed"),
        ("FAILED", "Failed"),
    ]

    session_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="web_voice_sessions",
    )
    member = models.ForeignKey(
        "WellnessMember",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="voice_sessions",
    )
    agent_name = models.CharField(max_length=150, default="GPT")
    agent_version = models.CharField(max_length=50, blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.FloatField(default=0.0)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="ACTIVE",
        db_index=True,
    )
    detected_language = models.CharField(max_length=50, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "Web Voice Session"
        verbose_name_plural = "Web Voice Sessions"

    def mark_ended(self, status="COMPLETED", error_message=""):
        now = timezone.now()
        if not self.ended_at:
            self.ended_at = now
        if self.started_at and self.ended_at:
            self.duration_seconds = max(
                0.0, round((self.ended_at - self.started_at).total_seconds(), 2)
            )
        self.status = status
        if error_message:
            self.error_message = error_message
        self.save(update_fields=["ended_at", "duration_seconds", "status", "error_message"])

    def __str__(self):
        return f"{self.session_id} ({self.agent_name} - {self.status})"


class WebVoiceMessage(models.Model):
    """Stores individual user/assistant transcript turns for a WebVoiceSession."""

    ROLE_CHOICES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    session = models.ForeignKey(
        WebVoiceSession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    text = models.TextField()
    language = models.CharField(max_length=50, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "Web Voice Message"
        verbose_name_plural = "Web Voice Messages"

    def __str__(self):
        return f"[{self.role}] {self.text[:60]}"


class WebVoiceSessionInsight(models.Model):
    """AI-extracted participant details and conversation outcome for a WebVoiceSession."""

    session = models.OneToOneField(
        WebVoiceSession,
        on_delete=models.CASCADE,
        related_name="insight",
    )
    user_name = models.CharField(max_length=150, blank=True, default="")
    address = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    dob = models.CharField(max_length=50, blank=True, default="")
    email = models.CharField(max_length=150, blank=True, default="")
    emergency_contact_name = models.CharField(max_length=150, blank=True, default="")
    emergency_relationship = models.CharField(max_length=80, blank=True, default="")
    emergency_phone = models.CharField(max_length=50, blank=True, default="")
    pcp_name = models.CharField(max_length=150, blank=True, default="")
    pcp_contact_info = models.TextField(blank=True, default="")
    outcome = models.CharField(max_length=100, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    raw_extraction = models.JSONField(default=dict, blank=True)
    extracted_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-extracted_at"]
        verbose_name = "Web Voice Session Insight"
        verbose_name_plural = "Web Voice Session Insights"

    def __str__(self):
        return f"Insight for {self.session.session_id} ({self.outcome or 'Pending'})"


class WellnessMember(models.Model):
    """Registered senior participant for the AIA-NY Senior Wellness Program."""

    id = models.CharField(max_length=32, primary_key=True)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, db_index=True)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-registered_at"]
        verbose_name = "Wellness Member"
        verbose_name_plural = "Wellness Members"

    def __str__(self):
        return f"{self.id} - {self.name} ({self.phone})"


class WellnessCheckIn(models.Model):
    """Daily attendance check-in record (one per phone per date_key)."""

    METHOD_CHOICES = [
        ("qr_scan", "QR Scan"),
        ("manual", "Manual"),
    ]

    id = models.CharField(max_length=40, primary_key=True)
    member = models.ForeignKey(
        WellnessMember,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="check_ins",
    )
    member_id_code = models.CharField(max_length=32, blank=True, default="", db_index=True)
    member_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, db_index=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    date_key = models.DateField(db_index=True)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="manual")

    class Meta:
        ordering = ["-timestamp"]
        verbose_name = "Wellness Check-In"
        verbose_name_plural = "Wellness Check-Ins"
        constraints = [
            models.UniqueConstraint(
                fields=["phone", "date_key"],
                name="unique_wellness_checkin_phone_date",
            )
        ]

    def __str__(self):
        return f"{self.id} - {self.member_name} ({self.date_key})"

