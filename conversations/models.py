from django.db import models

# Create your models here.
from django.db import models
from agents.models import VoiceAgent


class ConversationLog(models.Model):
    agent = models.ForeignKey(VoiceAgent, on_delete=models.CASCADE)
    user_message = models.TextField()
    agent_reply = models.TextField()
    source = models.CharField(max_length=20, default="api")
    created_at = models.DateTimeField(auto_now_add=True)

class ConversationSession(models.Model):
    agent = models.ForeignKey(VoiceAgent, on_delete=models.CASCADE)
    session_id = models.CharField(max_length=255)
    current_intent = models.CharField(max_length=100, blank=True, null=True)
    stage = models.CharField(max_length=100, blank=True, null=True)
    state = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.agent.name} - {self.session_id}"
    


class Conversation(models.Model):
    agent = models.ForeignKey(VoiceAgent, on_delete=models.CASCADE)
    campaign_id = models.IntegerField(null=True, blank=True, db_index=True)

    session_id = models.CharField(max_length=100, unique=True)
    stream_sid = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    user_number = models.CharField(max_length=20)

    CALL_TYPE_CHOICES = [
        ("INBOUND", "Inbound"),
        ("OUTBOUND", "Outbound"),
    ]
    call_type = models.CharField(
        max_length=10,
        choices=CALL_TYPE_CHOICES,
        default="OUTBOUND",
        db_index=True
    )

    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user_number} - {self.session_id}"


class Message(models.Model):
    ROLE_CHOICES = [
        ("user", "User"),
        ("bot", "Bot"),
    ]

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    text = models.TextField()

    created_at = models.DateTimeField(auto_now_add=True)


class LeadAnalysis(models.Model):
    """Post-call LLM analysis — lead scoring and detail extraction."""
    LEAD_LEVELS = [
        ("hot", "Hot — Interested to buy"),
        ("warm", "Warm — Mid-level interest"),
        ("cold", "Cold — Low interest"),
        ("not_interested", "Not Interested"),
    ]

    conversation = models.OneToOneField(
        Conversation,
        on_delete=models.CASCADE,
        related_name="lead_analysis"
    )
    agent = models.ForeignKey(VoiceAgent, on_delete=models.CASCADE)

    lead_level = models.CharField(max_length=20, choices=LEAD_LEVELS)
    user_name = models.CharField(max_length=255, blank=True, default="")
    user_email = models.CharField(max_length=255, blank=True, default="")
    user_phone = models.CharField(max_length=50, blank=True, default="")
    interest_topic = models.CharField(max_length=255, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    raw_analysis = models.JSONField(default=dict, blank=True)
    appointment_date = models.CharField(max_length=255, blank=True, default="")
    analyzed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.lead_level.upper()} — {self.user_name or 'Unknown'} ({self.conversation.session_id[:8]})"

    class Meta:
        verbose_name = "Lead Analysis"
        verbose_name_plural = "Lead Analyses"
        ordering = ["-analyzed_at"]


class CallDetailRecord(models.Model):
    """Telecom CDR data received via webhook after each call ends."""
    DISPOSITION_CHOICES = [
        ("ANSWERED", "Answered"),
        ("NO ANSWER", "No Answer"),
        ("BUSY", "Busy"),
        ("FAILED", "Failed"),
    ]
    CALL_TYPE_CHOICES = [
        ("INBOUND", "Inbound"),
        ("OUTBOUND", "Outbound"),
    ]

    conversation = models.OneToOneField(
        Conversation,
        on_delete=models.CASCADE,
        related_name="cdr",
        null=True, blank=True,
        help_text="Matched conversation (via recording_file_name → session_id)"
    )

    # Raw telecom fields
    telecom_call_id = models.IntegerField(help_text="Telecom internal call ID")
    phone_number = models.CharField(max_length=20)
    calldate = models.DateTimeField()
    did = models.CharField(max_length=20, help_text="DID number (bot phone number)")
    duration = models.IntegerField(default=0, help_text="Call duration in seconds")
    disposition = models.CharField(max_length=20, choices=DISPOSITION_CHOICES, default="ANSWERED")
    call_type = models.CharField(max_length=10, choices=CALL_TYPE_CHOICES, default="OUTBOUND")
    answer_time = models.DateTimeField(null=True, blank=True)
    uniqueid = models.CharField(max_length=50, unique=True, help_text="Telecom unique ID")
    recording_file_name = models.CharField(max_length=255, blank=True, default="")

    # Internal tracking
    matched = models.BooleanField(default=False, help_text="Whether matched to a Conversation")
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        status = "✅" if self.matched else "❌"
        return f"{status} {self.phone_number} — {self.disposition} ({self.duration}s)"

    class Meta:
        verbose_name = "Call Detail Record"
        verbose_name_plural = "Call Detail Records"
        ordering = ["-received_at"]


import math

def calculate_billed_seconds(duration_seconds):
    """
    Calculates billable seconds based on stepped minute billing with +1 min bonus when >30s:
      - 0 sec => 0 min (0s)
      - 1 to 30 sec => 1 min (60s)
      - 31 to 60 sec => 2 min (120s)
      - 61 to 90 sec => 2 min (120s)
      - 91 to 120 sec => 3 min (180s)
      - 121 to 150 sec => 3 min (180s)
      - 151 to 180 sec => 4 min (240s)
      etc.
    """
    if not duration_seconds or duration_seconds <= 0:
        return 0
    dur = float(duration_seconds)
    full_mins = int(dur // 60)
    rem_secs = dur % 60

    if rem_secs == 0:
        billed_mins = full_mins + 1 if full_mins > 0 else 0
    elif rem_secs <= 30:
        billed_mins = full_mins + 1
    else:  # rem_secs > 30
        billed_mins = full_mins + 2

    return int(billed_mins * 60)



class SarvamAgent(models.Model):
    """
    Stores Sarvam AI Agent platform credentials for each configured voice agent.
    Enables multi-agent support — each agent has its own dashboard, calls, and credentials.
    """
    name = models.CharField(max_length=100, help_text="Human-readable agent name, e.g. 'Raahi - iiiEM'")
    slug = models.SlugField(unique=True, help_text="URL-safe identifier, e.g. 'raahi-iiiem', 'new-agent'")
    description = models.TextField(blank=True, default="", help_text="What this agent does")

    # Sarvam AI Platform credentials
    org_id = models.CharField(max_length=150, help_text="SARVAM_ORG_ID")
    workspace_id = models.CharField(max_length=150, help_text="SARVAM_WORKSPACE_ID")
    app_id = models.CharField(max_length=150, help_text="SARVAM_AGENT_ID (app_id on Sarvam platform)")
    api_key = models.CharField(max_length=300, help_text="SARVAM_AGENT_API_KEY (sk_samvaad_...)")
    connection_id = models.CharField(max_length=150, help_text="SARVAM_CONNECTION_ID")
    agent_phone = models.CharField(max_length=25, help_text="Phone number Sarvam dials from, e.g. +917971414121")
    webhook_domain = models.CharField(
        max_length=300,
        default="",
        blank=True,
        help_text="Public domain for CDR webhooks, e.g. https://yourngrok.ngrok-free.dev"
    )

    # Call Minute Allocation & Limits (Configured exclusively by Superadmin)
    allocated_minutes = models.FloatField(
        default=5000.0,
        help_text="Total call minutes limit allocated by Superadmin (e.g. 5000.0 mins)"
    )
    extra_used_seconds = models.FloatField(
        default=0.0,
        help_text="Additional manual seconds used adjustment by Superadmin"
    )

    # Public Demo Link Configuration
    is_demo_active = models.BooleanField(
        default=True,
        help_text="Allow public client demo testing via unique demo link"
    )
    demo_title = models.CharField(
        max_length=150,
        blank=True,
        default="",
        help_text="Custom title for demo page, e.g. 'Royal Enfield AI Voice Consultant'"
    )
    demo_subtitle = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Custom description for demo page, e.g. 'Experience real-time motorcycle test drive inquiries'"
    )
    demo_company_name = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Company/Brand name shown on demo page"
    )
    demo_accent_color = models.CharField(
        max_length=30,
        blank=True,
        default="#0284c7",
        help_text="Brand accent color hex for demo page (e.g. #0284c7, #e11d48, #d97706)"
    )
    demo_max_daily_calls_per_number = models.PositiveIntegerField(
        default=3,
        help_text="Maximum demo calls allowed per phone number in 24 hours"
    )
    demo_allow_recording_playback = models.BooleanField(
        default=True,
        help_text="Show audio recording and AI call summary on demo page after call ends"
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def demo_url(self):
        """Relative public demo link for this agent."""
        return f"/demo/{self.slug}/"

    @property
    def display_demo_title(self):
        return self.demo_title.strip() if self.demo_title else f"{self.name} — AI Voice Bot"

    @property
    def display_demo_subtitle(self):
        if self.demo_subtitle:
            return self.demo_subtitle.strip()
        if self.description:
            return self.description.strip()
        return "Experience real-time interactive voice AI conversations"

    @property
    def display_demo_company(self):
        return self.demo_company_name.strip() if self.demo_company_name else self.name

    @property
    def total_used_seconds(self):
        """Calculates total billed seconds from all call records using 60s (1 min) pulse."""
        if hasattr(self, '_cached_used_seconds'):
            return self._cached_used_seconds
        from django.core.cache import cache
        c_key = f"sarvam_agent_used_sec_{self.id}"
        cached_val = cache.get(c_key)
        if cached_val is not None:
            self._cached_used_seconds = cached_val
            return cached_val
        from django.db.models import Sum
        billed_sum = self.call_records.aggregate(total=Sum('billed_seconds'))['total'] or 0
        used = float(billed_sum) + float(self.extra_used_seconds)
        cache.set(c_key, used, timeout=30)
        self._cached_used_seconds = used
        return self._cached_used_seconds

    @property
    def total_used_minutes(self):
        """Total billed minutes (used_seconds / 60.0)."""
        return round(self.total_used_seconds / 60.0, 2)

    @property
    def remaining_minutes(self):
        """Remaining minutes available for this agent."""
        return max(0.0, round(float(self.allocated_minutes) - (self.total_used_seconds / 60.0), 2))

    @property
    def remaining_seconds(self):
        """Remaining seconds available."""
        return max(0.0, (float(self.allocated_minutes) * 60.0) - self.total_used_seconds)

    @property
    def is_minutes_exhausted(self):
        """True if agent has no remaining balance for at least 1 pulse (60 sec / 1 min)."""
        return self.remaining_seconds < 60.0

    @property
    def usage_percentage(self):
        """Percentage of allocated minutes consumed."""
        if self.allocated_minutes <= 0:
            return 100.0 if self.total_used_seconds > 0 else 0.0
        pct = (self.total_used_minutes / float(self.allocated_minutes)) * 100.0
        return min(100.0, round(pct, 1))

    def __str__(self):
        return f"{self.name} ({self.remaining_minutes}m left)"

    class Meta:
        verbose_name = "Sarvam Agent"
        verbose_name_plural = "Sarvam Agents"
        ordering = ["name"]


class SarvamAgentMinuteAdjustment(models.Model):
    """
    Audit log of manual additions/subtractions of minutes by SuperAdmin.
    """
    ACTION_CHOICES = [
        ("ADD", "Add Minutes"),
        ("SUBTRACT", "Subtract Minutes"),
        ("SET", "Set Total Limit"),
    ]

    agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.CASCADE,
        related_name="minute_adjustments"
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    minutes_amount = models.FloatField(help_text="Amount of minutes added/subtracted or new total")
    previous_allocated_minutes = models.FloatField(default=0.0)
    new_allocated_minutes = models.FloatField(default=0.0)
    adjusted_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True, blank=True
    )
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.agent.name}: {self.action} {self.minutes_amount}m (Now: {self.new_allocated_minutes}m)"

    class Meta:
        verbose_name = "Sarvam Agent Minute Adjustment"
        verbose_name_plural = "Sarvam Agent Minute Adjustments"
        ordering = ["-created_at"]


class AITokenUsageLog(models.Model):
    """
    Tracks daily AI LLM token consumption (prompt, completion, total) across features & agents.
    """
    usage_date = models.DateField(db_index=True)
    feature = models.CharField(max_length=80, default="General AI", db_index=True)
    model_name = models.CharField(max_length=80, default="gpt-4.1-mini")
    agent_name = models.CharField(max_length=120, blank=True, default="")
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.usage_date} | {self.feature} | {self.total_tokens} tokens"

    class Meta:
        verbose_name = "AI Token Usage Log"
        verbose_name_plural = "AI Token Usage Logs"
        ordering = ["-created_at"]


class ServerErrorLog(models.Model):
    """
    Automatic audit history of all 4xx and 5xx HTTP errors & unhandled exceptions.
    """
    series = models.CharField(max_length=10, db_index=True, help_text="4xx or 5xx")
    status_code = models.PositiveIntegerField(db_index=True)
    method = models.CharField(max_length=10, default="GET")
    path = models.CharField(max_length=500, db_index=True)
    query_string = models.TextField(blank=True, default="")
    user_display = models.CharField(max_length=150, blank=True, default="Anonymous")
    ip_address = models.CharField(max_length=64, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    traceback_text = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"[{self.status_code}] {self.method} {self.path}"

    class Meta:
        verbose_name = "Server Error Log (4xx / 5xx)"
        verbose_name_plural = "Server Error Logs (4xx / 5xx)"
        ordering = ["-created_at"]


class SarvamCallRecord(models.Model):
    """
    Stores all Sarvam AI Agent outbound calls and incoming CDR webhooks.
    """
    # Link to which Sarvam agent made this call
    sarvam_agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="call_records",
        help_text="Which Sarvam voice agent made this call"
    )
    # Link to optional campaign and retry stage
    campaign = models.ForeignKey(
        'SarvamCampaign',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="call_records",
        help_text="Campaign this call belongs to"
    )
    campaign_stage = models.IntegerField(default=1, help_text="1=Main, 2=Retry 1, 3=Retry 2")
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="sarvam_call_records",
        help_text="User/subuser who initiated this call"
    )

    attempt_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    interaction_id = models.CharField(max_length=200, blank=True, null=True, db_index=True)
    phone_number = models.CharField(max_length=50)
    candidate_name = models.CharField(max_length=255, default="Candidate")
    language = models.CharField(max_length=50, default="hi-IN")
    applied_position = models.CharField(max_length=255, default="Admission Counselor")
    status = models.CharField(max_length=100, default="DIALING")
    call_type = models.CharField(max_length=50, default="Live Call")   # e.g. "Live Call", "Test Call", "Excel: Campaign", "Demo Call"
    is_demo_call = models.BooleanField(
        default=False,
        db_index=True,
        help_text="True if this call was triggered via the public agent demo link"
    )
    duration_seconds = models.FloatField(default=0.0)
    billed_seconds = models.IntegerField(
        default=0,
        help_text="Billed seconds calculated with 60s (1 min) pulse (e.g. 1s->60s, 61s->120s)"
    )
    start_time = models.DateTimeField(null=True, blank=True)           # Sarvam start time
    audio_url = models.TextField(blank=True, null=True)
    summary = models.JSONField(default=dict, blank=True)
    transcript = models.TextField(blank=True, null=True)
    
    # CRM Lead Pipeline & Callback Management
    pipeline_stage = models.CharField(
        max_length=50,
        default="NEW",
        blank=True,
        db_index=True,
        help_text="CRM Stage: NEW, INTERESTED, CALLBACK, CONVERTED, LOST"
    )
    callback_datetime = models.DateTimeField(null=True, blank=True, db_index=True)
    callback_notes = models.TextField(blank=True, default="")
    is_callback_completed = models.BooleanField(default=False, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def effective_pipeline_stage(self):
        """Returns manual pipeline_stage if set and not default, otherwise infers from call outcome."""
        if self.pipeline_stage and self.pipeline_stage != "NEW":
            return self.pipeline_stage

        st = (self.status or "").upper().strip()
        # Fallback to locked Sarvam CDR status or AI summary final_status if DB status is still generic
        if st in ["", "COMPLETED", "ANSWERED", "GENERAL_INQUIRY", "DIALING", "PENDING", "IN_PROGRESS", "QUEUED"]:
            if isinstance(self.summary, dict):
                fallback_st = (
                    self.summary.get("sarvam_status")
                    or self.summary.get("final_status")
                    or self.summary.get("customer_intent")
                    or ""
                )
                if fallback_st:
                    st = str(fallback_st).upper().strip()

        if st in ["INTERVIEW", "INTERESTED", "HIGH_INTENT", "POSITIVE", "CONFIRMED", "BOOKING_CONFIRMED"]:
            return "INTERESTED"
        elif st in ["CALLBACK", "FOLLOW_UP", "WHATSAPP"] or (self.callback_datetime and not self.is_callback_completed):
            return "CALLBACK"
        elif st in ["CONVERTED", "WON", "ENROLLED"]:
            return "CONVERTED"
        elif st in ["NOT_INTERESTED", "DECLINED", "REJECTED", "MISMATCH", "ROLE_MISMATCH"]:
            return "LOST"
        return self.pipeline_stage or "NEW"

    def save(self, *args, **kwargs):
        if not self.language:
            self.language = "hi-IN"
        if not self.candidate_name:
            self.candidate_name = "Candidate"
        if not self.applied_position:
            self.applied_position = "Admission Counselor"
        # Always normalize status to canonical uppercase so PostgreSQL queries & cards match 100%
        if self.status and isinstance(self.status, str):
            raw_clean = self.status.strip()
            if raw_clean:
                try:
                    from conversations.services.call_summarizer import normalize_sarvam_explicit_status
                    normalized = normalize_sarvam_explicit_status(raw_clean)
                    self.status = normalized if normalized else raw_clean.upper()
                except Exception:
                    self.status = raw_clean.upper()
        self.billed_seconds = calculate_billed_seconds(self.duration_seconds)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.candidate_name} ({self.phone_number}) - {self.status}"

    class Meta:
        verbose_name = "Sarvam Call Record"
        verbose_name_plural = "Sarvam Call Records"
        ordering = ["-created_at"]


class SarvamCampaign(models.Model):
    """
    Represents a bulk Excel calling campaign with a 3-stage lifecycle:
    Stage 1: Main Campaign (all leads)
    Stage 2: Retry #1 (missed calls from Stage 1)
    Stage 3: Retry #2 / Final (missed calls from Stage 2)
    """
    STAGE_CHOICES = [
        (1, "Stage 1: Main Campaign"),
        (2, "Stage 2: Retry #1"),
        (3, "Stage 3: Final Retry #2"),
        (4, "All Stages Completed"),
    ]

    STATUS_CHOICES = [
        ("QUEUED", "Queued"),
        ("RUNNING_MAIN", "Running Main Campaign"),
        ("WAITING_RETRY_1", "Waiting for Retry #1 (5-Min Gap)"),
        ("RUNNING_RETRY_1", "Running Retry #1"),
        ("WAITING_RETRY_2", "Waiting for Final Retry (5-Min Gap)"),
        ("RUNNING_RETRY_2", "Running Retry #2 (Final)"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]

    name = models.CharField(max_length=255, default="Excel Campaign")
    sarvam_agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="campaigns",
        help_text="Sarvam voice agent used for this campaign"
    )
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="sarvam_campaigns"
    )
    excel_file_name = models.CharField(max_length=255, blank=True, default="")
    total_leads = models.IntegerField(default=0)
    current_stage = models.IntegerField(choices=STAGE_CHOICES, default=1)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default="QUEUED")

    # Stage metrics
    stage_1_dispatched = models.IntegerField(default=0)
    stage_1_answered = models.IntegerField(default=0)
    stage_1_missed = models.IntegerField(default=0)

    stage_2_dispatched = models.IntegerField(default=0)
    stage_2_answered = models.IntegerField(default=0)
    stage_2_missed = models.IntegerField(default=0)

    stage_3_dispatched = models.IntegerField(default=0)
    stage_3_answered = models.IntegerField(default=0)
    stage_3_missed = models.IntegerField(default=0)

    answered_count = models.IntegerField(default=0)
    missed_count = models.IntegerField(default=0)
    delay_seconds = models.IntegerField(default=10)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Campaign #{self.id} — {self.name} ({self.status})"

    class Meta:
        verbose_name = "Sarvam Campaign"
        verbose_name_plural = "Sarvam Campaigns"
        ordering = ["-created_at"]


class SarvamCampaignLead(models.Model):
    """
    Individual lead within a SarvamCampaign, tracking call outcome across all 3 stages.
    """
    LEAD_STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("ANSWERED", "Answered / Picked Up"),
        ("MISSED", "Missed / No Answer"),
        ("FAILED", "Failed"),
        ("SKIPPED", "Skipped (Already Picked Up)"),
    ]

    FINAL_OUTCOME_CHOICES = [
        ("IN_PROGRESS", "In Progress"),
        ("ANSWERED", "Answered / Picked Up"),
        ("MISSED_ALL_RETRIES", "Missed All 3 Attempts"),
        ("FAILED", "Failed"),
    ]

    campaign = models.ForeignKey(
        SarvamCampaign,
        on_delete=models.CASCADE,
        related_name="leads"
    )
    candidate_name = models.CharField(max_length=255, default="Candidate")
    phone_number = models.CharField(max_length=50)
    applied_position = models.CharField(max_length=255, default="Admission Counselor")
    language = models.CharField(max_length=50, default="hi-IN")
    extra_variables = models.JSONField(default=dict, blank=True)

    # Stage 1 (Main)
    stage_1_call = models.ForeignKey(
        SarvamCallRecord,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="stage_1_lead"
    )
    stage_1_status = models.CharField(max_length=50, choices=LEAD_STATUS_CHOICES, default="PENDING")

    # Stage 2 (Retry 1)
    stage_2_call = models.ForeignKey(
        SarvamCallRecord,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="stage_2_lead"
    )
    stage_2_status = models.CharField(max_length=50, choices=LEAD_STATUS_CHOICES, default="SKIPPED")

    # Stage 3 (Retry 2 - Final)
    stage_3_call = models.ForeignKey(
        SarvamCallRecord,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="stage_3_lead"
    )
    stage_3_status = models.CharField(max_length=50, choices=LEAD_STATUS_CHOICES, default="SKIPPED")

    final_status = models.CharField(max_length=50, choices=FINAL_OUTCOME_CHOICES, default="IN_PROGRESS")
    total_attempts = models.IntegerField(default=0)
    last_call_record = models.ForeignKey(
        SarvamCallRecord,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="latest_lead"
    )
    extra_data = models.JSONField(
        default=dict,
        blank=True,
        help_text="Dynamic Excel/CSV variables like car_model, model, city, area, budget"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.candidate_name} ({self.phone_number}) - Final: {self.final_status}"

    class Meta:
        verbose_name = "Sarvam Campaign Lead"
        verbose_name_plural = "Sarvam Campaign Leads"
        ordering = ["id"]


class SystemMaintenanceConfig(models.Model):
    """Simple System Maintenance Toggle for Production Deployments."""
    is_active = models.BooleanField(default=False)
    message = models.CharField(
        max_length=255,
        default="System is under maintenance for 10 minutes. Please try again after 10 minutes."
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Maintenance: {'ON' if self.is_active else 'OFF'}"

    @classmethod
    def get_config(cls):
        config, _ = cls.objects.get_or_create(id=1)
        return config





class KylasCityAgentMapping(models.Model):
    """
    Dedicated City/Center-to-Agent Mapping table for Kylas CRM & third-party webhooks.
    Matches campaign values (e.g. 'Rajkot', 'Vadodara', 'Ahmedabad', 'Delhi', etc.)
    or city names to the assigned Sarvam Voice Agent.
    Allows dynamic add/edit/delete in Django Admin without any code changes.
    """
    city_name = models.CharField(
        max_length=100,
        unique=True,
        help_text="City or Center name as received in payload, e.g. 'Rajkot', 'Vadodara', 'Ahmedabad'"
    )
    sarvam_agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.CASCADE,
        related_name="city_mappings",
        help_text="Sarvam Voice Agent assigned to handle calls for this city/center"
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Enable or disable call routing for this city"
    )
    notes = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional remarks (e.g. 'Handled by Rajkot local counselor team')"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        if self.city_name:
            self.city_name = self.city_name.strip()

    def __str__(self):
        status = "Active" if self.is_active else "Inactive"
        return f"{self.city_name} -> {self.sarvam_agent.name} ({status})"

    class Meta:
        verbose_name = "Kylas City Agent Mapping"
        verbose_name_plural = "Kylas City Agent Mappings"
        ordering = ["city_name"]


class SarvamAgentVersionMapping(models.Model):
    """
    Per-Agent Sarvam Commit / Version Mapping (just like KylasCityAgentMapping).
    When an active mapping exists for a SarvamAgent, outbound calls strictly play
    that pinned commit version (`app_version: <int>`).
    When no mapping exists or `is_active=False`, calls fall back to `version_filter: "latest"`.
    """
    sarvam_agent = models.OneToOneField(
        SarvamAgent,
        on_delete=models.CASCADE,
        related_name="version_mapping",
        help_text="Sarvam Voice Agent whose calls should run on a specific commit/version number"
    )
    version_number = models.PositiveIntegerField(
        help_text="Preferred Sarvam commit/version number in digits (e.g. 3, 5, 28)"
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Checked = strictly use this version number. Unchecked = fall back to latest working version."
    )
    notes = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Optional remarks (e.g. 'Client approved commit v28')"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_pinned_version(cls, sarvam_agent):
        """Returns int version_number if an active mapping exists for this agent, else None."""
        if not sarvam_agent or not getattr(sarvam_agent, "id", None):
            return None
        try:
            mapping = cls.objects.filter(sarvam_agent_id=sarvam_agent.id, is_active=True).only("version_number").first()
            if mapping and mapping.version_number:
                return int(mapping.version_number)
        except Exception:
            pass
        return None

    def __str__(self):
        status = "Active" if self.is_active else "Inactive (using latest)"
        return f"{self.sarvam_agent.name} -> v{self.version_number} ({status})"

    class Meta:
        verbose_name = "Sarvam Agent Version Mapping"
        verbose_name_plural = "Sarvam Agent Version Mappings"
        ordering = ["sarvam_agent__name"]


class KylasWebhookConfig(models.Model):
    """
    Global control settings for third-party / Kylas CRM webhook calling.
    Completely isolated: controls only incoming Kylas webhook call triggers.
    """
    CALLING_MODE_CHOICES = [
        ("MAPPED_ONLY", "Only Active Mapped Cities (Calls ONLY cities checked [✓] in City Mappings list)"),
        ("ALL_CITIES", "All Cities (Mapped cities use assigned agent, unmapped use default agent)"),
    ]


    is_enabled = models.BooleanField(
        default=True,
        help_text="Master toggle for Kylas CRM outbound calls. If turned OFF, incoming leads are skipped without ringing."
    )
    calling_mode = models.CharField(
        max_length=30,
        choices=CALLING_MODE_CHOICES,
        default="MAPPED_ONLY",
        help_text="Choose whether to trigger calls for ONLY mapped cities (e.g. Ahmedabad only) or for ALL cities."
    )
    default_fallback_agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="kylas_default_configs",
        help_text="Default voice agent used when calling_mode is 'ALL_CITIES' and the city is not explicitly mapped."
    )
    log_skipped_calls = models.BooleanField(
        default=True,
        help_text="If enabled, leads that are skipped (e.g. from non-allowed cities) are recorded with status 'SKIPPED' for full audit visibility."
    )
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_config(cls):
        config = cls.objects.first()
        if not config:
            config = cls.objects.create(
                is_enabled=True,
                calling_mode="MAPPED_ONLY",
                log_skipped_calls=True,
            )
        return config

    def __str__(self):
        status = "Active" if self.is_enabled else "Paused"
        if self.calling_mode == "MAPPED_ONLY":
            active_cities = list(
                KylasCityAgentMapping.objects.filter(is_active=True).values_list("city_name", flat=True)
            )
            count = len(active_cities)
            cities_preview = ", ".join(active_cities[:3])
            if count > 3:
                cities_preview += f" +{count - 3} more"
            mode_label = f"Only Active Cities ({count} Enabled: {cities_preview if count > 0 else 'None'})"
        else:
            mode_label = "All Cities (All leads trigger calls)"
        return f"Kylas Calling Config: {status} | Mode: {mode_label}"

    class Meta:
        verbose_name = "Kylas Webhook Calling Control"
        verbose_name_plural = "Kylas Webhook Calling Control"


class KylasWebhookLeadAudit(models.Model):
    """
    Complete end-to-end audit log for EVERY incoming Kylas / third-party webhook lead.
    Tracks:
      1. Exact receipt proof (timestamp, Lead ID, raw phone, normalized phone, campaign/city, raw JSON payload)
      2. Call trigger proof (TRIGGERED, SKIPPED, BLOCKED, FAILED + exact reason + Sarvam attempt_id & response)
      3. Call connection outcome (DIALING, CONNECTED, NO_ANSWER, BUSY, REJECTED, FAILED, NOT_TRIGGERED)
      4. Post-call Kylas CRM sync proof (SUCCESS / ERROR + Kylas call log ID + Lead temperature sync)
    """
    TRIGGER_STATUS_CHOICES = [
        ("RECEIVED", "Received (Processing)"),
        ("TRIGGERED", "Call Triggered"),
        ("SKIPPED", "Skipped (City / Config Rule)"),
        ("BLOCKED", "Blocked (Invalid Phone / No Minutes / No Agent)"),
        ("FAILED", "Failed (Sarvam API Error)"),
    ]

    CALL_OUTCOME_CHOICES = [
        ("NOT_TRIGGERED", "Not Triggered"),
        ("DIALING", "Dialing / Awaiting CDR"),
        ("CONNECTED", "Connected (Answered)"),
        ("NO_ANSWER", "Not Connected (No Answer)"),
        ("BUSY", "Not Connected (Busy)"),
        ("REJECTED", "Not Connected (Rejected / Declined)"),
        ("FAILED", "Call Failed"),
    ]

    KYLAS_PUSH_CHOICES = [
        ("PENDING", "Pending"),
        ("NOT_APPLICABLE", "Not Applicable"),
        ("SUCCESS", "Pushed to Kylas"),
        ("ERROR", "Kylas Push Error"),
        ("SKIPPED", "Skipped"),
    ]

    # 1. Webhook Receipt Details
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    webhook_event = models.CharField(max_length=100, blank=True, default="")
    webhook_event_id = models.CharField(max_length=150, blank=True, default="", db_index=True)
    crm_lead_id = models.CharField(max_length=100, blank=True, default="", db_index=True)
    candidate_name = models.CharField(max_length=255, blank=True, default="")
    raw_phone = models.CharField(max_length=100, blank=True, default="")
    normalized_phone = models.CharField(max_length=50, blank=True, default="", db_index=True)
    campaign_name = models.CharField(max_length=255, blank=True, default="")
    lead_city = models.CharField(max_length=255, blank=True, default="")
    detected_city = models.CharField(max_length=255, blank=True, default="", db_index=True)
    routing_source = models.CharField(max_length=100, blank=True, default="")
    routed_agent = models.ForeignKey(
        SarvamAgent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="kylas_webhook_audits",
    )
    raw_payload = models.JSONField(default=dict, blank=True)

    # 2. Outbound Call Trigger Proof
    trigger_status = models.CharField(
        max_length=30,
        choices=TRIGGER_STATUS_CHOICES,
        default="RECEIVED",
        db_index=True,
    )
    trigger_reason = models.TextField(blank=True, default="")
    trigger_attempts = models.IntegerField(default=0)
    sarvam_attempt_id = models.CharField(max_length=150, blank=True, default="", db_index=True)
    sarvam_http_status = models.IntegerField(null=True, blank=True)
    sarvam_response = models.JSONField(default=dict, blank=True)
    call_record = models.ForeignKey(
        SarvamCallRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="kylas_webhook_audits",
    )

    # 3. Call Connection / CDR Outcome Proof
    call_outcome_status = models.CharField(
        max_length=30,
        choices=CALL_OUTCOME_CHOICES,
        default="NOT_TRIGGERED",
        db_index=True,
    )
    cdr_received = models.BooleanField(default=False, db_index=True)
    cdr_received_at = models.DateTimeField(null=True, blank=True)
    interaction_id = models.CharField(max_length=200, blank=True, default="", db_index=True)
    call_duration_seconds = models.FloatField(default=0.0)
    lead_temperature = models.CharField(max_length=50, blank=True, default="")
    call_summary = models.TextField(blank=True, default="")
    recording_url = models.TextField(blank=True, default="")

    # 4. Kylas CRM Post-Call Sync Proof
    kylas_push_status = models.CharField(
        max_length=30,
        choices=KYLAS_PUSH_CHOICES,
        default="PENDING",
        db_index=True,
    )
    kylas_call_log_id = models.CharField(max_length=100, blank=True, default="")
    kylas_push_error = models.TextField(blank=True, default="")
    kylas_temp_sync_status = models.CharField(max_length=100, blank=True, default="")

    updated_at = models.DateTimeField(auto_now=True)

    @property
    def was_call_triggered(self):
        return self.trigger_status == "TRIGGERED"

    def __str__(self):
        phone_disp = self.normalized_phone or self.raw_phone or "No Phone"
        return f"Lead #{self.crm_lead_id or 'N/A'} | {self.candidate_name or 'Unknown'} ({phone_disp}) - {self.trigger_status} / {self.call_outcome_status}"

    class Meta:
        verbose_name = "Kylas Webhook Lead Audit"
        verbose_name_plural = "Kylas Webhook Lead Audits"
        ordering = ["-received_at"]
        indexes = [
            models.Index(fields=["received_at", "trigger_status"]),
            models.Index(fields=["received_at", "call_outcome_status"]),
        ]


class DailyCampaignSummaryConfig(models.Model):
    """
    Configuration for automated daily campaign and telephony summary emails.
    Allows easy addition/removal of recipient email addresses via Admin or Dashboard API.
    """
    is_enabled = models.BooleanField(
        default=True,
        help_text="Enable or disable automated daily summary emails"
    )
    recipient_emails = models.TextField(
        default="voiceagents@jmstech.co",
        help_text="Comma-separated or newline-separated recipient email addresses"
    )
    send_time = models.CharField(
        max_length=10,
        default="20:00",
        help_text="Time to send the daily report (24-hour format in IST, e.g. 20:00 for 8:00 PM)"
    )
    last_sent_date = models.DateField(
        null=True,
        blank=True,
        help_text="Date on which the summary email was last successfully sent (prevents duplicate sends on the same day)"
    )
    include_agent_minutes = models.BooleanField(
        default=True,
        help_text="Include remaining minutes balance for all Sarvam agents"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        status = "ENABLED" if self.is_enabled else "PAUSED"
        return f"Daily Campaign Summary Email: {status} (Send at {self.send_time} IST)"

    @classmethod
    def get_config(cls):
        config, _ = cls.objects.get_or_create(id=1)
        return config

    def get_clean_email_list(self):
        """Returns clean list of recipient emails."""
        raw = self.recipient_emails or ""
        import re
        parts = re.split(r"[,;\n\r]+", raw)
        clean = [p.strip() for p in parts if p.strip() and "@" in p and "." in p]
        return clean

    class Meta:
        verbose_name = "Daily Campaign Summary Email Config"
        verbose_name_plural = "Daily Campaign Summary Email Config"

