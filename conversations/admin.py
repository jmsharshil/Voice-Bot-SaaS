from django.contrib import admin
from django.utils.html import format_html
from .models import (
    ConversationLog, ConversationSession, Conversation, Message,
    LeadAnalysis, CallDetailRecord, SarvamCallRecord, SarvamAgent,
    SarvamCampaign, SarvamCampaignLead, SarvamAgentMinuteAdjustment, AITokenUsageLog, ServerErrorLog
)


@admin.register(ServerErrorLog)
class ServerErrorLogAdmin(admin.ModelAdmin):
    list_display = ("series_badge", "status_code", "method", "path", "user_display", "ip_address", "created_at")
    list_filter = ("series", "status_code", "method", "created_at")
    search_fields = ("path", "error_message", "traceback_text", "user_display", "ip_address")
    readonly_fields = ("series", "status_code", "method", "path", "query_string", "user_display", "ip_address", "error_message", "traceback_text", "created_at")
    date_hierarchy = "created_at"

    def series_badge(self, obj):
        if obj.series == "5xx":
            return format_html('<span style="background:#fee2e2;color:#991b1b;padding:2px 8px;border-radius:999px;font-weight:700;">5xx</span>')
        return format_html('<span style="background:#fef3c7;color:#92400e;padding:2px 8px;border-radius:999px;font-weight:700;">4xx</span>')
    series_badge.short_description = "Series"


@admin.register(AITokenUsageLog)
class AITokenUsageLogAdmin(admin.ModelAdmin):
    list_display = ("usage_date", "feature", "agent_name", "model_name", "prompt_tokens", "completion_tokens", "total_tokens", "created_at")
    list_filter = ("usage_date", "feature", "model_name")
    search_fields = ("feature", "agent_name", "model_name")
    readonly_fields = ("usage_date", "feature", "model_name", "agent_name", "prompt_tokens", "completion_tokens", "total_tokens", "created_at")
    date_hierarchy = "usage_date"


@admin.register(SarvamAgentMinuteAdjustment)
class SarvamAgentMinuteAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("agent", "action", "minutes_amount", "previous_allocated_minutes", "new_allocated_minutes", "adjusted_by", "note", "created_at")
    list_filter = ("action", "agent", "created_at")
    search_fields = ("agent__name", "note")
    readonly_fields = ("previous_allocated_minutes", "new_allocated_minutes", "adjusted_by", "created_at")

    fieldsets = (
        ("Minute Adjustment Details", {
            "fields": ("agent", "action", "minutes_amount", "note"),
            "description": "Select an agent and action (Add, Subtract, or Set). Saving will instantly update the agent's live call minutes quota."
        }),
        ("Audit Metadata (Auto-calculated)", {
            "fields": ("previous_allocated_minutes", "new_allocated_minutes", "adjusted_by", "created_at"),
            "classes": ("collapse",),
        }),
    )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.adjusted_by = request.user if request.user.is_authenticated else None
            old_allocated = obj.agent.allocated_minutes
            obj.previous_allocated_minutes = old_allocated

            if obj.action == "ADD":
                obj.agent.allocated_minutes += float(obj.minutes_amount)
            elif obj.action == "SUBTRACT":
                obj.agent.allocated_minutes = max(0.0, float(obj.agent.allocated_minutes) - float(obj.minutes_amount))
            elif obj.action == "SET":
                obj.agent.allocated_minutes = max(0.0, float(obj.minutes_amount))

            obj.new_allocated_minutes = obj.agent.allocated_minutes
            obj.agent.save(update_fields=["allocated_minutes"])

            if not obj.note:
                obj.note = f"Manual adjustment via Admin by {request.user.username if request.user else 'Admin'}: {obj.action} {obj.minutes_amount} mins"

        super().save_model(request, obj, form, change)


@admin.register(SarvamAgent)
class SarvamAgentAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "demo_link_display", "allocated_minutes_display", "used_minutes_display", "remaining_minutes_display", "status_badge", "agent_phone", "is_active")
    search_fields = ("name", "slug", "app_id", "agent_phone", "demo_title", "demo_company_name")
    list_filter = ("is_active", "is_demo_active")
    readonly_fields = ("used_minutes_display", "remaining_minutes_display", "demo_preview_url", "created_at", "updated_at")
    actions = ["add_500_minutes", "add_1000_minutes", "add_5000_minutes", "deduct_500_minutes", "reset_5000_minutes"]

    def save_model(self, request, obj, form, change):
        if change and "allocated_minutes" in form.changed_data:
            old_allocated = form.initial.get("allocated_minutes", obj.allocated_minutes)
            new_allocated = obj.allocated_minutes
            diff = new_allocated - old_allocated
            action = "ADD" if diff > 0 else ("SUBTRACT" if diff < 0 else "SET")
            SarvamAgentMinuteAdjustment.objects.create(
                agent=obj,
                action=action,
                minutes_amount=abs(diff),
                previous_allocated_minutes=old_allocated,
                new_allocated_minutes=new_allocated,
                adjusted_by=request.user if request.user.is_authenticated else None,
                note=f"Direct edit on SarvamAgent page by {request.user.username if request.user else 'Admin'}: {old_allocated}m -> {new_allocated}m"
            )
        super().save_model(request, obj, form, change)

    fieldsets = (
        ("Identity", {
            "fields": ("name", "slug", "description", "is_active")
        }),
        ("Client Demo Link Configuration", {
            "fields": (
                "is_demo_active",
                "demo_preview_url",
                "demo_title",
                "demo_subtitle",
                "demo_company_name",
                "demo_accent_color",
                "demo_max_daily_calls_per_number",
                "demo_allow_recording_playback",
            ),
            "description": "Configure the standalone, public client pitch link for this bot (e.g. /demo/<slug>/)."
        }),
        ("Call Minutes & Quota (SuperAdmin)", {
            "fields": ("allocated_minutes", "extra_used_seconds", "used_minutes_display", "remaining_minutes_display"),
            "description": "Exclusively configured by SuperAdmin. Controls outbound call & campaign limits."
        }),
        ("Sarvam Platform Credentials", {
            "fields": ("org_id", "workspace_id", "app_id", "api_key", "connection_id", "agent_phone", "webhook_domain"),
            "classes": ("collapse",),
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
        }),
    )

    def demo_link_display(self, obj):
        if not obj.is_demo_active:
            return format_html('<span style="color:#94a3b8; font-size:11px;">Disabled</span>')
        url = obj.demo_url
        return format_html(
            '<a href="{}" target="_blank" style="display:inline-flex; align-items:center; gap:4px; background:#e0f2fe; color:#0284c7; padding:2px 8px; border-radius:6px; font-weight:700; text-decoration:none; font-size:11px;">'
            '🔗 /demo/{}/'
            '</a>',
            url, obj.slug
        )
    demo_link_display.short_description = "Demo Link"

    def demo_preview_url(self, obj):
        if not obj or not obj.id:
            return "Save first to generate URL"
        url = obj.demo_url
        return format_html(
            '<a href="{}" target="_blank" style="font-weight:700; color:#0284c7; text-decoration:underline; font-size:13px;">'
            'Open Public Demo: {}'
            '</a>',
            url, url
        )
    demo_preview_url.short_description = "Public Demo URL"

    def allocated_minutes_display(self, obj):
        return f"{obj.allocated_minutes:,.1f} mins"
    allocated_minutes_display.short_description = "Allocated"

    def used_minutes_display(self, obj):
        return f"{obj.total_used_minutes:,.2f} mins ({obj.total_used_seconds:,.0f}s)"
    used_minutes_display.short_description = "Used (30s Pulse)"

    def remaining_minutes_display(self, obj):
        rem = obj.remaining_minutes
        if rem <= 0:
            return format_html('<span style="color:#dc2626; font-weight:700;">0.0 mins (Exhausted)</span>')
        return format_html('<span style="color:#16a34a; font-weight:700;">{} mins</span>', f"{rem:,.2f}")
    remaining_minutes_display.short_description = "Remaining"

    def status_badge(self, obj):
        if obj.is_minutes_exhausted:
            return format_html('<span style="background:#fee2e2; color:#b91c1c; padding:3px 8px; border-radius:12px; font-weight:600; font-size:11px;">🔴 Limit Over</span>')
        pct = obj.usage_percentage
        return format_html('<span style="background:#dcfce7; color:#15803d; padding:3px 8px; border-radius:12px; font-weight:600; font-size:11px;">🟢 Active ({}% used)</span>', f"{pct:.1f}")
    status_badge.short_description = "Balance Status"

    # SuperAdmin Bulk Actions
    def add_500_minutes(self, request, queryset):
        for agent in queryset:
            old = agent.allocated_minutes
            agent.allocated_minutes += 500.0
            agent.save(update_fields=["allocated_minutes"])
            SarvamAgentMinuteAdjustment.objects.create(
                agent=agent, action="ADD", minutes_amount=500.0,
                previous_allocated_minutes=old, new_allocated_minutes=agent.allocated_minutes,
                adjusted_by=request.user, note="Bulk Action: Added 500 minutes via Django Admin"
            )
        self.message_user(request, "Added 500 minutes to selected agent(s).")
    add_500_minutes.short_description = "⚡ Add 500 Minutes to selected agents"

    def add_1000_minutes(self, request, queryset):
        for agent in queryset:
            old = agent.allocated_minutes
            agent.allocated_minutes += 1000.0
            agent.save(update_fields=["allocated_minutes"])
            SarvamAgentMinuteAdjustment.objects.create(
                agent=agent, action="ADD", minutes_amount=1000.0,
                previous_allocated_minutes=old, new_allocated_minutes=agent.allocated_minutes,
                adjusted_by=request.user, note="Bulk Action: Added 1,000 minutes via Django Admin"
            )
        self.message_user(request, "Added 1,000 minutes to selected agent(s).")
    add_1000_minutes.short_description = "⚡ Add 1,000 Minutes to selected agents"

    def add_5000_minutes(self, request, queryset):
        for agent in queryset:
            old = agent.allocated_minutes
            agent.allocated_minutes += 5000.0
            agent.save(update_fields=["allocated_minutes"])
            SarvamAgentMinuteAdjustment.objects.create(
                agent=agent, action="ADD", minutes_amount=5000.0,
                previous_allocated_minutes=old, new_allocated_minutes=agent.allocated_minutes,
                adjusted_by=request.user, note="Bulk Action: Added 5,000 minutes via Django Admin"
            )
        self.message_user(request, "Added 5,000 minutes to selected agent(s).")
    add_5000_minutes.short_description = "⚡ Add 5,000 Minutes to selected agents"

    def deduct_500_minutes(self, request, queryset):
        for agent in queryset:
            old = agent.allocated_minutes
            agent.allocated_minutes = max(0.0, agent.allocated_minutes - 500.0)
            agent.save(update_fields=["allocated_minutes"])
            SarvamAgentMinuteAdjustment.objects.create(
                agent=agent, action="SUBTRACT", minutes_amount=500.0,
                previous_allocated_minutes=old, new_allocated_minutes=agent.allocated_minutes,
                adjusted_by=request.user, note="Bulk Action: Deducted 500 minutes via Django Admin"
            )
        self.message_user(request, "Deducted 500 minutes from selected agent(s).")
    deduct_500_minutes.short_description = "🔻 Subtract 500 Minutes from selected agents"

    def reset_5000_minutes(self, request, queryset):
        for agent in queryset:
            old = agent.allocated_minutes
            agent.allocated_minutes = 5000.0
            agent.save(update_fields=["allocated_minutes"])
            SarvamAgentMinuteAdjustment.objects.create(
                agent=agent, action="SET", minutes_amount=5000.0,
                previous_allocated_minutes=old, new_allocated_minutes=5000.0,
                adjusted_by=request.user, note="Bulk Action: Reset quota to 5,000 minutes via Django Admin"
            )
        self.message_user(request, "Reset quota to 5,000 minutes for selected agent(s).")
    reset_5000_minutes.short_description = "🔄 Reset Quota to 5,000 Minutes"


@admin.register(SarvamCampaign)
class SarvamCampaignAdmin(admin.ModelAdmin):
    list_display = (
        "id", "name", "sarvam_agent", "current_stage_badge", "status_badge",
        "total_leads", "answered_count", "missed_count", "created_by", "created_at"
    )
    list_filter = ("status", "current_stage", "sarvam_agent", "created_at")
    search_fields = ("name", "excel_file_name", "sarvam_agent__name")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)

    def current_stage_badge(self, obj):
        stages = {
            1: "Stage 1: Main",
            2: "Stage 2: Retry #1",
            3: "Stage 3: Final Retry #2",
            4: "Completed"
        }
        return stages.get(obj.current_stage, f"Stage {obj.current_stage}")
    current_stage_badge.short_description = "Current Stage"

    def status_badge(self, obj):
        color = "#16a34a" if obj.status == "COMPLETED" else ("#dc2626" if obj.status == "CANCELLED" else "#0284c7")
        return format_html('<span style="color:{}; font-weight:700;">{}</span>', color, obj.status)
    status_badge.short_description = "Status"


@admin.register(SarvamCampaignLead)
class SarvamCampaignLeadAdmin(admin.ModelAdmin):
    list_display = (
        "id", "candidate_name", "phone_number", "campaign", "applied_position",
        "stage_1_status", "stage_2_status", "stage_3_status", "final_status", "created_at"
    )
    list_filter = ("final_status", "stage_1_status", "stage_2_status", "stage_3_status", "campaign")
    search_fields = ("candidate_name", "phone_number", "applied_position")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("id",)


@admin.register(SarvamCallRecord)
class SarvamCallRecordAdmin(admin.ModelAdmin):
    list_display = (
        "candidate_name", "phone_number", "sarvam_agent", "is_demo_call", "campaign", "campaign_stage", "status",
        "duration_seconds", "billed_seconds", "call_type", "created_at",
    )
    list_filter = ("is_demo_call", "status", "call_type", "language", "sarvam_agent", "campaign_stage")
    search_fields = ("candidate_name", "phone_number", "attempt_id", "interaction_id")
    readonly_fields = ("billed_seconds", "created_at", "updated_at")
    ordering = ("-created_at",)



@admin.register(ConversationLog)
class ConversationLogAdmin(admin.ModelAdmin):
    list_display = ("agent", "user_message", "created_at")
    search_fields = ("agent__name", "user_message")


@admin.register(ConversationSession)
class ConversationSessionAdmin(admin.ModelAdmin):
    list_display = (
        "agent",
        "session_id",
        "current_intent",
        "stage",
        "created_at",
        "updated_at",
    )
    search_fields = ("session_id", "agent__name")
    list_filter = ("agent", "current_intent", "stage")
    readonly_fields = ("created_at", "updated_at")

from django.utils.html import format_html
from django.urls import reverse

@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "user_number", "session_id", "campaign_link", "agent", "started_at", "ended_at")
    search_fields = ("user_number", "session_id", "stream_sid", "campaign_id")
    list_filter = ("agent", "started_at")
    readonly_fields = ("started_at",)

    def campaign_link(self, obj):
        if obj.campaign_id:
            try:
                url = reverse('admin:bot_campaign_change', args=[obj.campaign_id])
                return format_html('<a href="{}">Campaign #{}</a>', url, obj.campaign_id)
            except:
                return f"Campaign #{obj.campaign_id}"
        return "—"
    campaign_link.short_description = "Campaign"


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "role", "text_snippet", "created_at")
    list_filter = ("role", "created_at")
    search_fields = ("conversation__user_number", "text")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)

    def text_snippet(self, obj):
        return obj.text[:60] + "..." if len(obj.text) > 60 else obj.text
    text_snippet.short_description = "Message Text"


@admin.register(LeadAnalysis)
class LeadAnalysisAdmin(admin.ModelAdmin):
    list_display = (
        "lead_level",
        "user_name",
        "user_email",
        "user_phone",
        "interest_topic",
        "agent",
        "analyzed_at",
    )
    list_filter = ("lead_level", "agent")
    search_fields = ("user_name", "user_email", "user_phone", "interest_topic", "summary")
    readonly_fields = ("conversation", "agent", "raw_analysis", "analyzed_at")
    ordering = ("-analyzed_at",)


@admin.register(CallDetailRecord)
class CallDetailRecordAdmin(admin.ModelAdmin):
    list_display = (
        "phone_number",
        "did",
        "disposition",
        "duration",
        "call_type",
        "matched",
        "calldate",
        "received_at",
    )
    list_filter = ("disposition", "call_type", "matched", "did")
    search_fields = ("phone_number", "uniqueid", "recording_file_name")
    readonly_fields = ("received_at",)
    ordering = ("-received_at",)


from .models import KylasCityAgentMapping, SarvamAgentVersionMapping

@admin.register(KylasCityAgentMapping)
class KylasCityAgentMappingAdmin(admin.ModelAdmin):
    list_display = ("city_name", "sarvam_agent", "is_active", "notes", "updated_at")
    list_filter = ("is_active", "sarvam_agent")
    search_fields = ("city_name", "notes", "sarvam_agent__name")
    list_editable = ("is_active",)
    ordering = ("city_name",)


@admin.register(SarvamAgentVersionMapping)
class SarvamAgentVersionMappingAdmin(admin.ModelAdmin):
    list_display = ("sarvam_agent", "version_number", "is_active", "notes", "updated_at")
    list_filter = ("is_active", "sarvam_agent")
    search_fields = ("sarvam_agent__name", "sarvam_agent__slug", "notes")
    list_editable = ("version_number", "is_active")
    ordering = ("sarvam_agent__name",)


from .models import KylasWebhookConfig

@admin.register(KylasWebhookConfig)
class KylasWebhookConfigAdmin(admin.ModelAdmin):
    list_display = ("__str__", "is_enabled", "calling_mode", "default_fallback_agent", "log_skipped_calls", "updated_at")
    list_editable = ("is_enabled", "calling_mode", "default_fallback_agent", "log_skipped_calls")

    fieldsets = (
        ("Kylas Webhook Calling Control", {
            "fields": ("is_enabled", "calling_mode", "default_fallback_agent", "log_skipped_calls"),
            "description": (
                "<strong>Configure how incoming Kylas CRM leads trigger voice bot calls:</strong><br><br>"
                "• <b>Only Mapped Cities (Strict Whitelist)</b>: ONLY cities with an active mapping in 'Kylas City Agent Mappings' (e.g. Ahmedabad) will receive calls. Leads from other cities/states will NOT receive any calls.<br>"
                "• <b>All Cities</b>: Mapped cities call their designated agent; unmapped cities call using the Default Fallback Agent.<br>"
                "• <b>Master Switch (is_enabled)</b>: Uncheck to pause all Kylas calls anytime without deleting anything."
            )
        }),
    )

    def has_add_permission(self, request):
        return not KylasWebhookConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


from .models import KylasWebhookLeadAudit


@admin.register(KylasWebhookLeadAudit)
class KylasWebhookLeadAuditAdmin(admin.ModelAdmin):
    list_display = (
        "received_at_ist",
        "crm_lead_id",
        "candidate_name",
        "phone_display",
        "campaign_or_city",
        "routed_agent",
        "trigger_status_badge",
        "call_outcome_badge",
        "duration_display",
        "lead_temperature",
        "kylas_push_badge",
        "reason_short",
    )
    list_filter = (
        "trigger_status",
        "call_outcome_status",
        "kylas_push_status",
        "cdr_received",
        "routed_agent",
        "detected_city",
        "received_at",
    )
    search_fields = (
        "crm_lead_id",
        "candidate_name",
        "raw_phone",
        "normalized_phone",
        "campaign_name",
        "lead_city",
        "detected_city",
        "sarvam_attempt_id",
        "interaction_id",
        "trigger_reason",
    )
    readonly_fields = (
        "received_at",
        "updated_at",
        "webhook_event",
        "webhook_event_id",
        "crm_lead_id",
        "candidate_name",
        "raw_phone",
        "normalized_phone",
        "campaign_name",
        "lead_city",
        "detected_city",
        "routing_source",
        "routed_agent",
        "trigger_status",
        "trigger_reason",
        "trigger_attempts",
        "sarvam_attempt_id",
        "sarvam_http_status",
        "call_record",
        "call_outcome_status",
        "cdr_received",
        "cdr_received_at",
        "interaction_id",
        "call_duration_seconds",
        "lead_temperature",
        "call_summary",
        "recording_url",
        "kylas_push_status",
        "kylas_call_log_id",
        "kylas_push_error",
        "kylas_temp_sync_status",
        "raw_payload",
        "sarvam_response",
    )
    date_hierarchy = "received_at"
    ordering = ("-received_at",)
    list_per_page = 50
    actions = ["export_selected_proof_csv", "retry_failed_or_blocked_calls", "repush_cdr_to_kylas"]

    fieldsets = (
        ("1. Incoming Kylas Webhook Proof", {
            "fields": (
                "received_at",
                "webhook_event",
                "webhook_event_id",
                "crm_lead_id",
                "candidate_name",
                "raw_phone",
                "normalized_phone",
                "campaign_name",
                "lead_city",
                "detected_city",
                "routing_source",
                "routed_agent",
            )
        }),
        ("2. Outbound Call Trigger Proof", {
            "fields": (
                "trigger_status",
                "trigger_reason",
                "trigger_attempts",
                "sarvam_attempt_id",
                "sarvam_http_status",
                "call_record",
            )
        }),
        ("3. Call Connection & CDR Outcome Proof", {
            "fields": (
                "call_outcome_status",
                "cdr_received",
                "cdr_received_at",
                "interaction_id",
                "call_duration_seconds",
                "lead_temperature",
                "call_summary",
                "recording_url",
            )
        }),
        ("4. Kylas CRM Post-Call Push Proof", {
            "fields": (
                "kylas_push_status",
                "kylas_call_log_id",
                "kylas_push_error",
                "kylas_temp_sync_status",
            )
        }),
        ("5. Raw Technical Payloads (Evidence)", {
            "fields": ("raw_payload", "sarvam_response", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    def has_add_permission(self, request):
        return False

    def received_at_ist(self, obj):
        from zoneinfo import ZoneInfo
        if not obj.received_at:
            return "—"
        return obj.received_at.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d-%b-%Y %H:%M:%S")
    received_at_ist.short_description = "Received (IST)"
    received_at_ist.admin_order_field = "received_at"

    def phone_display(self, obj):
        if obj.normalized_phone:
            if obj.raw_phone and obj.raw_phone != obj.normalized_phone:
                return format_html('{} <span style="color:#64748b; font-size:10px;">(raw: {})</span>', obj.normalized_phone, obj.raw_phone)
            return obj.normalized_phone
        return format_html('<span style="color:#dc2626;">{}</span>', obj.raw_phone or "Missing")
    phone_display.short_description = "Phone"

    def campaign_or_city(self, obj):
        return obj.detected_city or obj.campaign_name or obj.lead_city or "—"
    campaign_or_city.short_description = "Center / City"

    def trigger_status_badge(self, obj):
        styles = {
            "TRIGGERED": ("#dcfce7", "#15803d", "✅ TRIGGERED"),
            "SKIPPED": ("#fef9c3", "#a16207", "⏭️ SKIPPED"),
            "BLOCKED": ("#ffedd5", "#c2410c", "🛑 BLOCKED"),
            "FAILED": ("#fee2e2", "#b91c1c", "❌ FAILED"),
            "RECEIVED": ("#e0f2fe", "#0369a1", "⏳ RECEIVED"),
        }
        bg, fg, label = styles.get(obj.trigger_status, ("#f1f5f9", "#334155", obj.trigger_status))
        return format_html(
            '<span style="background:{}; color:{}; padding:2px 8px; border-radius:10px; font-weight:700; font-size:11px; white-space:nowrap;">{}</span>',
            bg, fg, label
        )
    trigger_status_badge.short_description = "Trigger"
    trigger_status_badge.admin_order_field = "trigger_status"

    def call_outcome_badge(self, obj):
        styles = {
            "CONNECTED": ("#dcfce7", "#15803d", "📞 CONNECTED"),
            "DIALING": ("#dbeafe", "#1d4ed8", "⏳ DIALING"),
            "NO_ANSWER": ("#ffedd5", "#c2410c", "📵 NO ANSWER"),
            "BUSY": ("#fef3c7", "#b45309", "📵 BUSY"),
            "REJECTED": ("#fee2e2", "#b91c1c", "📵 REJECTED"),
            "FAILED": ("#fee2e2", "#991b1b", "❌ FAILED"),
            "NOT_TRIGGERED": ("#f1f5f9", "#64748b", "— NOT CALLED"),
        }
        bg, fg, label = styles.get(obj.call_outcome_status, ("#f1f5f9", "#334155", obj.call_outcome_status))
        return format_html(
            '<span style="background:{}; color:{}; padding:2px 8px; border-radius:10px; font-weight:700; font-size:11px; white-space:nowrap;">{}</span>',
            bg, fg, label
        )
    call_outcome_badge.short_description = "Call Status"
    call_outcome_badge.admin_order_field = "call_outcome_status"

    def duration_display(self, obj):
        if obj.call_duration_seconds and obj.call_duration_seconds > 0:
            return f"{int(round(obj.call_duration_seconds))}s"
        return "0s"
    duration_display.short_description = "Duration"
    duration_display.admin_order_field = "call_duration_seconds"

    def kylas_push_badge(self, obj):
        if obj.kylas_push_status == "SUCCESS":
            suffix = f" (#{obj.kylas_call_log_id})" if obj.kylas_call_log_id else ""
            return format_html('<span style="color:#15803d; font-weight:700; font-size:11px;">✅ Pushed{}</span>', suffix)
        if obj.kylas_push_status == "ERROR":
            return format_html('<span style="color:#dc2626; font-weight:700; font-size:11px;">❌ Error</span>')
        if obj.kylas_push_status == "NOT_APPLICABLE":
            return format_html('<span style="color:#94a3b8; font-size:11px;">N/A</span>')
        return format_html('<span style="color:#64748b; font-size:11px;">{}</span>', obj.kylas_push_status)
    kylas_push_badge.short_description = "Kylas Sync"
    kylas_push_badge.admin_order_field = "kylas_push_status"

    def reason_short(self, obj):
        txt = obj.trigger_reason or ""
        return (txt[:65] + "...") if len(txt) > 65 else txt
    reason_short.short_description = "Reason / Proof"

    def export_selected_proof_csv(self, request, queryset):
        import csv
        import io
        from zoneinfo import ZoneInfo
        from django.http import HttpResponse
        from django.utils import timezone

        ist = ZoneInfo("Asia/Kolkata")
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "Audit ID", "Webhook Received (IST)", "Kylas Lead ID", "Lead Name",
            "Raw Phone", "Normalized Phone", "Campaign / Center", "Lead City",
            "Detected City", "Routing Source", "Assigned Agent", "Call Triggered?",
            "Trigger Status", "Trigger Reason / Error", "Sarvam Attempt ID",
            "Sarvam HTTP Status", "CDR Received?", "Call Outcome Status",
            "Duration (sec)", "Interaction ID", "Lead Temperature", "AI Call Summary",
            "Recording URL", "Kylas Push Status", "Kylas Call Log ID",
            "Kylas Push Error", "Kylas Temp Sync",
        ])
        for a in queryset.select_related("routed_agent").order_by("-received_at"):
            rec_ist = a.received_at.astimezone(ist).strftime("%Y-%m-%d %H:%M:%S IST") if a.received_at else ""
            writer.writerow([
                a.id, rec_ist, a.crm_lead_id, a.candidate_name,
                a.raw_phone, a.normalized_phone, a.campaign_name, a.lead_city,
                a.detected_city, a.routing_source, a.routed_agent.name if a.routed_agent else "",
                "YES" if a.trigger_status == "TRIGGERED" else "NO",
                a.trigger_status, a.trigger_reason, a.sarvam_attempt_id,
                a.sarvam_http_status or "", "YES" if a.cdr_received else "NO",
                a.call_outcome_status, a.call_duration_seconds, a.interaction_id,
                a.lead_temperature, a.call_summary, a.recording_url,
                a.kylas_push_status, a.kylas_call_log_id, a.kylas_push_error,
                a.kylas_temp_sync_status,
            ])

        filename = f"kylas_webhook_proof_selected_{timezone.now().astimezone(ist).strftime('%Y%m%d_%H%M%S')}.csv"
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{filename}"'
        return resp
    export_selected_proof_csv.short_description = "📥 Export Selected as Client Proof CSV"

    def retry_failed_or_blocked_calls(self, request, queryset):
        from conversations.incoming_webhooks import retry_kylas_webhook_audit
        retried_ok = 0
        retried_fail = 0
        skipped = 0
        for audit in queryset.select_related("routed_agent"):
            if audit.trigger_status not in ("FAILED", "BLOCKED"):
                skipped += 1
                continue
            ok, _ = retry_kylas_webhook_audit(audit)
            if ok:
                retried_ok += 1
            else:
                retried_fail += 1
        self.message_user(
            request,
            f"Retry complete: {retried_ok} triggered successfully, {retried_fail} still failed/blocked, {skipped} skipped (already triggered/skipped)."
        )
    retry_failed_or_blocked_calls.short_description = "🔄 Retry Triggering Selected FAILED / BLOCKED Calls"

    def repush_cdr_to_kylas(self, request, queryset):
        from conversations.services.kylas_sarvam_bridge import KylasService
        ok_count = 0
        err_count = 0
        for audit in queryset.select_related("call_record"):
            if not audit.crm_lead_id or not audit.cdr_received:
                continue
            rec = audit.call_record
            cdr_payload = {
                "interaction_id": audit.interaction_id,
                "call_summary": audit.call_summary,
                "lead_temperature": audit.lead_temperature,
                "call_outcome": audit.call_outcome_status.lower(),
            }
            if rec and isinstance(rec.summary, dict):
                for k in ("call_outcome", "lead_temperature", "lead_stage", "caller_sentiment", "plan_interest", "call_summary"):
                    if rec.summary.get(k) and not cdr_payload.get(k):
                        cdr_payload[k] = rec.summary.get(k)
            res = KylasService.log_call_activity(
                lead_id=audit.crm_lead_id,
                phone_number=audit.normalized_phone or audit.raw_phone,
                cdr_data=cdr_payload,
                recording_url=audit.recording_url or None,
                duration_seconds=audit.call_duration_seconds,
                start_time=rec.start_time if rec else audit.received_at,
            )
            if isinstance(res, dict) and res.get("status") == "success":
                audit.kylas_push_status = "SUCCESS"
                audit.kylas_call_log_id = str((res.get("data") or {}).get("id") or "")
                audit.kylas_push_error = ""
                audit.save(update_fields=["kylas_push_status", "kylas_call_log_id", "kylas_push_error", "updated_at"])
                ok_count += 1
            else:
                audit.kylas_push_status = "ERROR"
                audit.kylas_push_error = str(res)[:1000]
                audit.save(update_fields=["kylas_push_status", "kylas_push_error", "updated_at"])
                err_count += 1
        self.message_user(request, f"Kylas Re-Push complete: {ok_count} succeeded, {err_count} failed.")
    repush_cdr_to_kylas.short_description = "📡 Re-Push Selected CDRs to Kylas CRM"


from .models import DailyCampaignSummaryConfig

@admin.register(DailyCampaignSummaryConfig)
class DailyCampaignSummaryConfigAdmin(admin.ModelAdmin):
    list_display = ("__str__", "is_enabled", "send_time", "recipients_preview", "last_sent_date", "updated_at")
    list_editable = ("is_enabled", "send_time")
    readonly_fields = ("last_sent_date", "updated_at")

    fieldsets = (
        ("Automated Daily Summary Email Settings", {
            "fields": ("is_enabled", "send_time", "recipient_emails", "include_agent_minutes"),
            "description": (
                "<strong>Daily Campaign & Telephony Email Summary Configuration:</strong><br><br>"
                "• <b>Recipient Emails</b>: Enter all email addresses that should receive the daily summary (one per line or separated by commas).<br>"
                "• <b>Send Time</b>: 24-hour format in Indian Standard Time (IST), e.g. <code>20:00</code> for 8:00 PM.<br>"
                "• <b>Master Switch (is_enabled)</b>: Check to enable automatic daily sending; uncheck to pause anytime.<br>"
                "• <b>Agent Minutes</b>: Includes each agent's quota, minutes used today, and remaining balance."
            )
        }),
        ("Transmission History", {
            "fields": ("last_sent_date", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    def recipients_preview(self, obj):
        emails = obj.get_clean_email_list()
        count = len(emails)
        if count == 0:
            return format_html('<span style="color:#ef4444; font-weight:600;">No recipients configured</span>')
        preview = ", ".join(emails[:2])
        if count > 2:
            preview += f" (+{count - 2} more)"
        return format_html('<span style="color:#0284c7; font-weight:600;">{} ({} total)</span>', preview, count)
    recipients_preview.short_description = "Recipients"

    def has_add_permission(self, request):
        return not DailyCampaignSummaryConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

