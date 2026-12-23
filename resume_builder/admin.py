from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse

from .models import AgentResumeConfig, GeneratedResume


@admin.register(AgentResumeConfig)
class AgentResumeConfigAdmin(admin.ModelAdmin):
    list_display = (
        "sarvam_agent", "is_active", "auto_send_whatsapp",
        "whatsapp_template_name", "whatsapp_language_code",
        "template_style", "updated_at",
    )
    list_editable = ("is_active", "auto_send_whatsapp")
    list_filter = ("is_active", "auto_send_whatsapp", "template_style")
    search_fields = ("sarvam_agent__name", "sarvam_agent__slug")


@admin.register(GeneratedResume)
class GeneratedResumeAdmin(admin.ModelAdmin):
    list_display = (
        "id", "candidate_name", "candidate_phone", "sarvam_agent",
        "status", "whatsapp_status", "pdf_download_link", "created_at",
    )
    list_filter = ("status", "whatsapp_status", "sarvam_agent", "created_at")
    search_fields = ("candidate_name", "candidate_email", "candidate_phone", "call_record__interaction_id")
    readonly_fields = ("created_at", "updated_at", "whatsapp_sent_at", "whatsapp_error", "structured_data", "error_message")

    def pdf_download_link(self, obj):
        if obj.status == "READY" and obj.pdf_file:
            url = reverse("resume-download", kwargs={"call_record_id": obj.call_record_id})
            return format_html('<a href="{}" target="_blank">Download PDF</a>', url)
        return "-"

    pdf_download_link.short_description = "Resume PDF"
