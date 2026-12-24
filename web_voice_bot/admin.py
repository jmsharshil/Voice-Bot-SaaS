from django.contrib import admin
from .models import (
    WebVoiceMessage,
    WebVoiceSession,
    WebVoiceSessionInsight,
    WellnessCheckIn,
    WellnessMember,
)


class WebVoiceMessageInline(admin.TabularInline):
    model = WebVoiceMessage
    extra = 0
    readonly_fields = ("role", "text", "language", "created_at")


@admin.register(WebVoiceSession)
class WebVoiceSessionAdmin(admin.ModelAdmin):
    list_display = (
        "session_id",
        "user",
        "agent_name",
        "agent_version",
        "status",
        "duration_seconds",
        "detected_language",
        "started_at",
    )
    list_filter = ("status", "agent_name", "started_at")
    search_fields = ("session_id", "agent_name", "user__username")
    readonly_fields = ("session_id", "started_at", "ended_at", "duration_seconds")
    inlines = [WebVoiceMessageInline]


@admin.register(WebVoiceMessage)
class WebVoiceMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "role", "text", "language", "created_at")
    list_filter = ("role", "created_at")
    search_fields = ("text", "session__session_id")


@admin.register(WellnessMember)
class WellnessMemberAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "phone", "registered_at")
    search_fields = ("id", "name", "phone")
    readonly_fields = ("id", "registered_at")


@admin.register(WellnessCheckIn)
class WellnessCheckInAdmin(admin.ModelAdmin):
    list_display = ("id", "member_id_code", "member_name", "phone", "date_key", "method", "timestamp")
    list_filter = ("date_key", "method")
    search_fields = ("id", "member_id_code", "member_name", "phone")
    readonly_fields = ("id", "timestamp")


@admin.register(WebVoiceSessionInsight)
class WebVoiceSessionInsightAdmin(admin.ModelAdmin):
    list_display = ("session", "user_name", "phone", "dob", "email", "outcome", "extracted_at")
    list_filter = ("outcome", "extracted_at")
    search_fields = ("session__session_id", "user_name", "phone", "email", "emergency_contact_name", "pcp_name")
    readonly_fields = ("extracted_at",)
