from django import forms
from django.contrib import admin
from django.utils.html import format_html
from .models import AgentWhatsAppConfig, WhatsAppTemplate, WhatsAppRule, WhatsAppMessageLog
from .services.crypto import encrypt_secret, is_encrypted_value, SecretEncryptionError


class AgentWhatsAppConfigAdminForm(forms.ModelForm):
    """
    Write-only secure form for AgentWhatsAppConfig.
    - Never renders or exposes the stored Meta Access Token or App Secret back to the browser.
    - Encrypts newly entered credentials immediately via WHATSAPP_ENCRYPTION_KEY before saving.
    - Preserves existing encrypted credentials when fields are left blank.
    """
    access_token = forms.CharField(
        required=False,
        label="Meta Access Token",
        widget=forms.PasswordInput(
            render_value=False,
            attrs={
                "autocomplete": "new-password",
                "style": "width: 420px;",
            }
        ),
        help_text=(
            "Write-only & encrypted at rest. Enter your Meta Permanent System User Access Token "
            "when creating or rotating it. Leave blank to keep the currently saved token."
        ),
    )
    app_secret = forms.CharField(
        required=False,
        label="Meta App Secret",
        widget=forms.PasswordInput(
            render_value=False,
            attrs={
                "autocomplete": "new-password",
                "style": "width: 420px;",
            }
        ),
        help_text=(
            "Write-only & encrypted at rest. Accepts either your 32-character Meta App Secret "
            "(auto-computes appsecret_proof) OR a pre-computed 64-character appsecret_proof (sent directly). "
            "Leave blank to keep the currently saved value."
        ),
    )
    clear_app_secret = forms.BooleanField(
        required=False,
        label="Remove saved App Secret",
        help_text="Check this box and click Save to remove the stored App Secret (disables appsecret_proof).",
    )

    class Meta:
        model = AgentWhatsAppConfig
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._existing_access_token = (
            self.instance.access_token if (self.instance and self.instance.pk) else ""
        )
        self._existing_encrypted_secret = (
            self.instance.app_secret if (self.instance and self.instance.pk) else ""
        )
        # Never populate initial values so plaintext/ciphertext never reaches browser HTML
        self.initial["access_token"] = ""
        self.initial["app_secret"] = ""

        if self.instance and self.instance.pk and self.instance.has_access_token:
            self.fields["access_token"].widget.attrs["placeholder"] = (
                "🔒 Encrypted token saved — leave blank to keep existing"
            )
        else:
            self.fields["access_token"].widget.attrs["placeholder"] = (
                "Paste Meta Permanent Access Token (required — encrypted on save)"
            )

        if self.instance and self.instance.pk and self.instance.has_app_secret:
            self.fields["app_secret"].widget.attrs["placeholder"] = (
                "🔒 Encrypted secret saved — leave blank to keep existing"
            )
        else:
            self.fields["app_secret"].widget.attrs["placeholder"] = (
                "Paste Meta App Secret (optional — encrypted on save)"
            )

    def clean_access_token(self):
        raw_val = (self.cleaned_data.get("access_token") or "").strip()
        if not raw_val:
            return ""
        try:
            return encrypt_secret(raw_val)
        except SecretEncryptionError as exc:
            raise forms.ValidationError(str(exc))

    def clean_app_secret(self):
        raw_val = (self.cleaned_data.get("app_secret") or "").strip()
        if not raw_val:
            return ""
        try:
            return encrypt_secret(raw_val)
        except SecretEncryptionError as exc:
            raise forms.ValidationError(str(exc))

    def clean(self):
        cleaned = super().clean()

        # 1. Access Token handling (required on create; preserved & auto-encrypted on edit)
        new_token_encrypted = cleaned.get("access_token")
        if not new_token_encrypted:
            if self._existing_access_token:
                if is_encrypted_value(self._existing_access_token):
                    cleaned["access_token"] = self._existing_access_token
                else:
                    try:
                        cleaned["access_token"] = encrypt_secret(self._existing_access_token)
                    except SecretEncryptionError as exc:
                        self.add_error("access_token", str(exc))
            else:
                self.add_error("access_token", "Meta Access Token is required.")

        # 2. App Secret handling (optional; supports preserve or explicit clear)
        clear_flag = cleaned.get("clear_app_secret")
        new_secret_encrypted = cleaned.get("app_secret")

        if clear_flag and new_secret_encrypted:
            raise forms.ValidationError(
                "Please either enter a new Meta App Secret OR check 'Remove saved App Secret', not both."
            )

        if clear_flag:
            cleaned["app_secret"] = ""
        elif not new_secret_encrypted and self._existing_encrypted_secret:
            cleaned["app_secret"] = self._existing_encrypted_secret

        return cleaned


class WhatsAppTemplateInline(admin.TabularInline):
    model = WhatsAppTemplate
    extra = 0
    fields = ('template_name', 'language_code', 'category', 'header_type', 'is_active')
    show_change_link = True


class WhatsAppRuleInline(admin.TabularInline):
    model = WhatsAppRule
    extra = 0
    fields = ('rule_name', 'template', 'trigger_statuses', 'min_duration_seconds', 'is_active')
    show_change_link = True


@admin.register(AgentWhatsAppConfig)
class AgentWhatsAppConfigAdmin(admin.ModelAdmin):
    form = AgentWhatsAppConfigAdminForm
    list_display = ('agent', 'phone_display_number', 'phone_number_id', 'access_token_badge', 'app_secret_badge', 'is_active_badge', 'template_count', 'rule_count', 'updated_at')
    list_filter = ('is_active', 'api_version')
    search_fields = ('agent__name', 'phone_number_id', 'phone_display_number', 'waba_id')
    readonly_fields = ('access_token_status', 'app_secret_status')
    inlines = [WhatsAppTemplateInline, WhatsAppRuleInline]

    fieldsets = (
        ("Voice Agent Association", {
            "fields": ("agent", "is_active"),
            "description": "Select the Voice Agent that owns these credentials. If deactivated, no WhatsApp messages will ever be sent for this agent."
        }),
        ("Meta WhatsApp Cloud API Credentials", {
            "fields": (
                "phone_number_id",
                "waba_id",
                "access_token_status",
                "access_token",
                "app_secret_status",
                "app_secret",
                "clear_app_secret",
                "phone_display_number",
                "api_version",
            ),
            "description": "Credentials from your Meta for Developers App -> WhatsApp -> API Setup & App Settings -> Basic."
        }),
    )

    def access_token_status(self, obj):
        if obj and obj.pk and obj.has_access_token:
            if obj.is_access_token_encrypted:
                return format_html(
                    '<span style="color: #15803d; font-weight: bold;">🔒 Encrypted &amp; Saved</span> '
                    '<span style="color: #6b7280;">(token cannot be viewed — leave field blank to keep existing)</span>'
                )
            return format_html(
                '<span style="color: #d97706; font-weight: bold;">⚠️ Saved (Legacy Unencrypted)</span> '
                '<span style="color: #6b7280;">(click Save or run encrypt_whatsapp_credentials to encrypt)</span>'
            )
        return format_html(
            '<span style="color: #dc2626; font-weight: bold;">⚪ Not configured (Required)</span>'
        )
    access_token_status.short_description = "Access Token Status"

    def access_token_badge(self, obj):
        if obj.has_access_token and obj.is_access_token_encrypted:
            return format_html('<span style="color: #15803d; font-weight: bold;">🔒 Encrypted</span>')
        if obj.has_access_token:
            return format_html('<span style="color: #d97706; font-weight: bold;">⚠️ Legacy</span>')
        return format_html('<span style="color: #dc2626;">Missing</span>')
    access_token_badge.short_description = "Access Token"

    def app_secret_status(self, obj):
        if obj and obj.pk and obj.has_app_secret:
            return format_html(
                '<span style="color: #15803d; font-weight: bold;">🔒 Encrypted &amp; Saved</span> '
                '<span style="color: #6b7280;">(appsecret_proof enabled — secret cannot be viewed)</span>'
            )
        return format_html(
            '<span style="color: #6b7280;">⚪ Not configured (appsecret_proof not sent)</span>'
        )
    app_secret_status.short_description = "App Secret Status"

    def app_secret_badge(self, obj):
        if obj.has_app_secret:
            return format_html('<span style="color: #15803d; font-weight: bold;">🔒 Enabled</span>')
        return format_html('<span style="color: #9ca3af;">—</span>')
    app_secret_badge.short_description = "App Secret Proof"

    def is_active_badge(self, obj):
        if obj.is_active:
            return format_html('<span style="color: green; font-weight: bold;">● Active</span>')
        return format_html('<span style="color: red; font-weight: bold;">○ Inactive</span>')
    is_active_badge.short_description = "Status"

    def template_count(self, obj):
        return obj.templates.count()
    template_count.short_description = "Templates"

    def rule_count(self, obj):
        return obj.rules.count()
    rule_count.short_description = "Rules"


@admin.register(WhatsAppTemplate)
class WhatsAppTemplateAdmin(admin.ModelAdmin):
    list_display = ('template_name', 'agent_name', 'language_code', 'category', 'header_type', 'is_active', 'updated_at')
    list_filter = ('category', 'header_type', 'is_active', 'language_code', 'agent_config__agent')
    search_fields = ('template_name', 'agent_config__agent__name', 'description')

    fieldsets = (
        ("Agent Configuration", {
            "fields": ("agent_config", "is_active"),
        }),
        ("Meta Template Details", {
            "fields": ("template_name", "language_code", "category", "description"),
            "description": "Must match the approved template name in Meta Business Manager exactly."
        }),
        ("Header Attachment (Optional)", {
            "fields": ("header_type", "header_media_url", "header_filename"),
            "description": "If your Meta template includes a Document, Image, Video, or Text header."
        }),
        ("Body Variables Schema", {
            "fields": ("variables_schema",),
            "description": "JSON array of default variable keys for {{1}}, {{2}}, etc. E.g. ['candidate_name', 'summary.car_model']"
        }),
    )

    def agent_name(self, obj):
        return obj.agent_config.agent.name
    agent_name.short_description = "Agent"


@admin.register(WhatsAppRule)
class WhatsAppRuleAdmin(admin.ModelAdmin):
    list_display = ('rule_name', 'agent_name', 'template_display', 'trigger_event', 'trigger_statuses', 'min_duration_seconds', 'is_active_badge', 'created_at')
    list_filter = ('trigger_event', 'is_active', 'agent_config__agent')
    search_fields = ('rule_name', 'agent_config__agent__name', 'template__template_name', 'required_tag', 'required_keyword')

    fieldsets = (
        ("Rule Info & Target Agent", {
            "fields": ("agent_config", "rule_name", "template", "trigger_event", "is_active"),
            "description": "Select trigger_event: 'Post-Call' (runs after call ends) or 'In-Call' (runs live mid-call via Sarvam tool) or 'Both'."
        }),
        ("Trigger Conditions (When to Send)", {
            "fields": ("trigger_statuses", "min_duration_seconds", "required_tag", "required_keyword"),
            "description": "Configure when this message should be sent. Use 'ANY' or comma-separated statuses like 'INTERESTED,CALLBACK,CONFIRMED'."
        }),
        ("Dynamic Variable Customization", {
            "fields": ("variable_mappings", "header_media_url", "delay_seconds"),
            "description": (
                "Define template variables as JSON.<br>"
                "Example: <code>{\"1\": \"candidate_name\", \"2\": \"summary.car_model\", \"3\": \"agent_name\"}</code><br>"
                "Available keys: <code>candidate_name</code>, <code>agent_name</code>, <code>company_name</code>, "
                "<code>summary.car_model</code>, <code>summary.appointment_date</code>, <code>summary.product_interest</code>, "
                "<code>summary.call_summary</code>, or literal text."
            )
        }),
    )

    def agent_name(self, obj):
        return obj.agent_config.agent.name
    agent_name.short_description = "Agent"

    def template_display(self, obj):
        return f"{obj.template.template_name} ({obj.template.language_code})"
    template_display.short_description = "Template"

    def is_active_badge(self, obj):
        if obj.is_active:
            return format_html('<span style="color: green; font-weight: bold;">● Active</span>')
        return format_html('<span style="color: gray; font-weight: bold;">○ Disabled</span>')
    is_active_badge.short_description = "Status"


@admin.register(WhatsAppMessageLog)
class WhatsAppMessageLogAdmin(admin.ModelAdmin):
    list_display = ('recipient_phone', 'agent_name', 'template_name', 'trigger_type', 'status_badge', 'meta_message_id_short', 'call_record_link', 'created_at')
    list_filter = ('trigger_type', 'status', 'agent', 'template_name', 'created_at')
    search_fields = ('recipient_phone', 'agent__name', 'meta_message_id', 'template_name', 'error_message')
    readonly_fields = ('agent', 'call_record', 'rule', 'template_name', 'recipient_phone', 'trigger_type', 'status', 'meta_message_id', 'payload_sent', 'meta_response', 'error_message', 'created_at', 'updated_at')

    def agent_name(self, obj):
        return obj.agent.name if obj.agent else "—"
    agent_name.short_description = "Agent"

    def meta_message_id_short(self, obj):
        if obj.meta_message_id:
            return obj.meta_message_id[:16] + "..." if len(obj.meta_message_id) > 16 else obj.meta_message_id
        return "—"
    meta_message_id_short.short_description = "Meta Msg ID"

    def call_record_link(self, obj):
        if obj.call_record:
            return format_html('<a href="/admin/conversations/sarvamcallrecord/{}/change/">Call #{} ({})</a>', obj.call_record.id, obj.call_record.id, obj.call_record.candidate_name)
        return "—"
    call_record_link.short_description = "Call Record"

    def status_badge(self, obj):
        colors = {
            'QUEUED': '#f59e0b',
            'SENT': '#3b82f6',
            'DELIVERED': '#10b981',
            'READ': '#059669',
            'FAILED': '#ef4444',
            'SKIPPED': '#6b7280',
        }
        color = colors.get(obj.status, '#6b7280')
        return format_html('<span style="background-color: {}; color: white; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: bold;">{}</span>', color, obj.status)
    status_badge.short_description = "Status"

