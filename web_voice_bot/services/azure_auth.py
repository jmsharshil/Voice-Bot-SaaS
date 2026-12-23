import logging
import os
from dataclasses import dataclass

from azure.identity import ClientSecretCredential
from azure.identity.aio import ClientSecretCredential as AsyncClientSecretCredential

logger = logging.getLogger(__name__)

AI_FOUNDRY_SCOPE = "https://ai.azure.com/.default"


@dataclass(frozen=True)
class AzureVoiceLiveConfig:
    tenant_id: str
    client_id: str
    client_secret: str
    voicelive_endpoint: str
    project_endpoint: str
    project_name: str
    agent_name: str
    agent_version: str
    api_version: str = "2026-07-15"

    def missing_fields(self) -> list[str]:
        required = {
            "AZURE_TENANT_ID": self.tenant_id,
            "AZURE_CLIENT_ID": self.client_id,
            "AZURE_CLIENT_SECRET": self.client_secret,
            "AZURE_VOICELIVE_ENDPOINT": self.voicelive_endpoint,
            "AZURE_PROJECT_NAME": self.project_name,
            "AZURE_AGENT_NAME": self.agent_name,
        }
        return [key for key, val in required.items() if not val]

    @property
    def is_configured(self) -> bool:
        return len(self.missing_fields()) == 0


def get_voicelive_config() -> AzureVoiceLiveConfig:
    return AzureVoiceLiveConfig(
        tenant_id=os.getenv("AZURE_TENANT_ID", "").strip(),
        client_id=os.getenv("AZURE_CLIENT_ID", "").strip(),
        client_secret=os.getenv("AZURE_CLIENT_SECRET", "").strip(),
        voicelive_endpoint=os.getenv("AZURE_VOICELIVE_ENDPOINT", "").strip(),
        project_endpoint=os.getenv("AZURE_PROJECT_ENDPOINT", "").strip(),
        project_name=os.getenv("AZURE_PROJECT_NAME", "").strip(),
        agent_name=os.getenv("AZURE_AGENT_NAME", "").strip(),
        agent_version=os.getenv("AZURE_AGENT_VERSION", "").strip(),
        api_version=os.getenv("AZURE_VOICELIVE_API_VERSION", "2026-07-15").strip() or "2026-07-15",
    )


def get_sync_credential(config: AzureVoiceLiveConfig | None = None) -> ClientSecretCredential:
    cfg = config or get_voicelive_config()
    missing = [
        name
        for name, val in (
            ("AZURE_TENANT_ID", cfg.tenant_id),
            ("AZURE_CLIENT_ID", cfg.client_id),
            ("AZURE_CLIENT_SECRET", cfg.client_secret),
        )
        if not val
    ]
    if missing:
        raise ValueError(f"Missing Azure Entra credentials in environment: {', '.join(missing)}")

    return ClientSecretCredential(
        tenant_id=cfg.tenant_id,
        client_id=cfg.client_id,
        client_secret=cfg.client_secret,
    )


def get_async_credential(config: AzureVoiceLiveConfig | None = None) -> AsyncClientSecretCredential:
    cfg = config or get_voicelive_config()
    missing = [
        name
        for name, val in (
            ("AZURE_TENANT_ID", cfg.tenant_id),
            ("AZURE_CLIENT_ID", cfg.client_id),
            ("AZURE_CLIENT_SECRET", cfg.client_secret),
        )
        if not val
    ]
    if missing:
        raise ValueError(f"Missing Azure Entra credentials in environment: {', '.join(missing)}")

    return AsyncClientSecretCredential(
        tenant_id=cfg.tenant_id,
        client_id=cfg.client_id,
        client_secret=cfg.client_secret,
    )


def test_azure_auth(scope: str = AI_FOUNDRY_SCOPE) -> dict:
    """
    Verifies Entra ID service principal credentials by requesting an access token.
    Never returns the raw token string.
    """
    cfg = get_voicelive_config()
    credential = get_sync_credential(cfg)
    token = credential.get_token(scope)
    return {
        "authenticated": True,
        "scope": scope,
        "expires_on": token.expires_on,
        "agent_name": cfg.agent_name,
        "agent_version": cfg.agent_version,
        "project_name": cfg.project_name,
    }
