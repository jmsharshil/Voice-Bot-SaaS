"""
Management command to encrypt any legacy plaintext Meta credentials
(access_token and app_secret) already stored in AgentWhatsAppConfig.

Usage:
    python manage.py encrypt_whatsapp_credentials
"""

from django.core.management.base import BaseCommand, CommandError
from whatsapp_automation.models import AgentWhatsAppConfig
from whatsapp_automation.services.crypto import (
    SecretEncryptionError,
    encrypt_secret,
    is_encrypted_value,
)


class Command(BaseCommand):
    help = "Encrypts any existing plaintext Meta access_token / app_secret values in AgentWhatsAppConfig."

    def handle(self, *args, **options):
        configs = AgentWhatsAppConfig.objects.select_related("agent").all()
        if not configs.exists():
            self.stdout.write("No AgentWhatsAppConfig records found.")
            return

        encrypted_count = 0
        already_encrypted_count = 0

        for cfg in configs:
            updated_fields = []
            try:
                if cfg.access_token and not is_encrypted_value(cfg.access_token):
                    cfg.access_token = encrypt_secret(cfg.access_token)
                    updated_fields.append("access_token")

                if cfg.app_secret and not is_encrypted_value(cfg.app_secret):
                    cfg.app_secret = encrypt_secret(cfg.app_secret)
                    updated_fields.append("app_secret")
            except SecretEncryptionError as exc:
                raise CommandError(str(exc)) from exc

            if updated_fields:
                cfg.save(update_fields=updated_fields + ["updated_at"])
                encrypted_count += 1
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Encrypted {', '.join(updated_fields)} for agent '{cfg.agent.name}' (Config #{cfg.id})"
                    )
                )
            else:
                already_encrypted_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Encrypted {encrypted_count} config(s); {already_encrypted_count} already encrypted."
            )
        )
