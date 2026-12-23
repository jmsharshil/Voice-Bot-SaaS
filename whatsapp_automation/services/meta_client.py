"""
Meta WhatsApp Cloud API Client
===============================
Handles official Meta Cloud API template messaging with per-agent credentials.
Strictly isolated: every dispatch uses the specific agent's Phone Number ID and Access Token.
"""

import hashlib
import hmac
import logging
import re
import requests

logger = logging.getLogger(__name__)


_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def generate_appsecret_proof(access_token: str, app_secret: str) -> str:
    """
    Resolves Meta's required 64-character hex appsecret_proof.
    - If `app_secret` is already a pre-computed 64-character hex appsecret_proof,
      returns it directly (lowercase) without double-hashing.
    - Otherwise (standard 32-character Meta App Secret), computes
      HMAC-SHA256(key=app_secret, msg=access_token).
    Ref: https://developers.facebook.com/docs/graph-api/security/#appsecret_proof
    """
    cleaned_secret = str(app_secret).strip()
    if _HEX64_RE.fullmatch(cleaned_secret):
        return cleaned_secret.lower()

    return hmac.new(
        cleaned_secret.encode("utf-8"),
        str(access_token).strip().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def normalize_whatsapp_phone(raw_phone: str) -> str:
    """
    Normalizes phone numbers to standard Meta WhatsApp recipient format (digits only with country code).
    For Indian numbers: 10 digits -> prepends '91'.
    Strips leading '+', spaces, and dashes.
    """
    if not raw_phone:
        return ""
    digits = "".join(filter(str.isdigit, str(raw_phone)))
    if len(digits) == 10:
        return f"91{digits}"
    if digits.startswith("0") and len(digits) == 11:
        return f"91{digits[1:]}"
    return digits


class MetaWhatsAppClient:
    """
    Meta WhatsApp Cloud API client configured per agent.
    """

    def __init__(
        self,
        phone_number_id: str,
        access_token: str,
        api_version: str = "v21.0",
        app_secret: str = None,
    ):
        self.phone_number_id = str(phone_number_id).strip()
        self.access_token = str(access_token).strip()
        self.api_version = str(api_version or "v21.0").strip()
        self._app_secret = str(app_secret).strip() if app_secret else ""
        self.base_url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"

    def upload_media(
        self,
        file_bytes: bytes,
        filename: str = "Document.pdf",
        mime_type: str = "application/pdf",
        timeout: int = 15,
    ) -> dict:
        """
        Uploads a media file (e.g. dynamically generated PDF) to Meta's Cloud API
        and returns the resulting `media_id` for use in template DOCUMENT headers.
        """
        media_url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/media"
        headers = {"Authorization": f"Bearer {self.access_token}"}
        request_params = None
        if self._app_secret:
            request_params = {
                "appsecret_proof": generate_appsecret_proof(self.access_token, self._app_secret)
            }

        try:
            resp = requests.post(
                media_url,
                params=request_params,
                headers=headers,
                data={"messaging_product": "whatsapp"},
                files={"file": (filename, file_bytes, mime_type)},
                timeout=timeout,
            )
            resp_data = resp.json() if resp.content else {}
            if resp.status_code in (200, 201) and resp_data.get("id"):
                return {
                    "success": True,
                    "media_id": resp_data["id"],
                    "status_code": resp.status_code,
                    "response": resp_data,
                }
            err_msg = (resp_data.get("error") or {}).get("message") or resp.text
            return {
                "success": False,
                "status_code": resp.status_code,
                "error": err_msg,
                "response": resp_data,
            }
        except Exception as e:
            safe_err = re.sub(r"appsecret_proof=[^&\s'\"]+", "appsecret_proof=[REDACTED]", str(e))
            if self.access_token and self.access_token in safe_err:
                safe_err = safe_err.replace(self.access_token, "[REDACTED_TOKEN]")
            return {"success": False, "status_code": 500, "error": safe_err}

    def send_template_message(
        self,
        to_phone: str,
        template_name: str,
        language_code: str = "en",
        body_parameters: list = None,
        header_type: str = "NONE",
        header_media_url: str = None,
        header_media_id: str = None,
        header_filename: str = "Brochure.pdf",
        timeout: int = 8,
    ) -> dict:
        """
        Sends an approved Meta WhatsApp template message.

        Parameters:
            to_phone: Recipient phone number (e.g. +91 98765 43210)
            template_name: Approved template name in Meta
            language_code: e.g. 'en', 'hi', 'gu'
            body_parameters: List of string values for {{1}}, {{2}}, etc.
            header_type: 'NONE', 'DOCUMENT', 'IMAGE', 'VIDEO', 'TEXT'
            header_media_url: URL for document/image if header_type is media
            header_filename: Filename displayed for documents
            timeout: HTTP request timeout in seconds
        """
        clean_phone = normalize_whatsapp_phone(to_phone)
        if not clean_phone or len(clean_phone) < 10:
            return {
                "success": False,
                "error": f"Invalid recipient phone number: '{to_phone}'",
                "status_code": 400,
            }

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

        # Build template components
        components = []

        # 1. Header Component (Media / Text)
        ht = str(header_type or "NONE").upper()
        if ht != "NONE":
            media_link = str(header_media_url or "").strip()
            media_id_val = str(header_media_id or "").strip()
            if ht == "DOCUMENT" and (media_id_val or media_link):
                doc_obj = {"filename": header_filename or "Brochure.pdf"}
                if media_id_val:
                    doc_obj["id"] = media_id_val
                else:
                    doc_obj["link"] = media_link
                components.append({
                    "type": "header",
                    "parameters": [{
                        "type": "document",
                        "document": doc_obj,
                    }]
                })
            elif ht == "IMAGE":
                if not media_link:
                    # Safe fallback so Meta never throws (#132012 Format mismatch, expected IMAGE)
                    media_link = "https://images.unsplash.com/photo-1580587771525-78b9dba3b914?auto=format&fit=crop&w=1200&q=80"
                    logger.warning(f"⚠️ [META CLIENT]: Template '{template_name}' requires an IMAGE header, but no header_media_url was specified. Using default villa image fallback.")
                components.append({
                    "type": "header",
                    "parameters": [{
                        "type": "image",
                        "image": {
                            "link": media_link
                        }
                    }]
                })
            elif ht == "VIDEO" and media_link:
                components.append({
                    "type": "header",
                    "parameters": [{
                        "type": "video",
                        "video": {
                            "link": media_link
                        }
                    }]
                })
            elif ht == "TEXT" and media_link:
                components.append({
                    "type": "header",
                    "parameters": [{
                        "type": "text",
                        "text": str(media_link)
                    }]
                })

        # 2. Body Component (Positional Parameters {{1}}, {{2}}, etc.)
        if body_parameters and isinstance(body_parameters, list):
            params = []
            for val in body_parameters:
                # Meta requires non-empty string for each variable
                v_str = str(val).strip() if val is not None else ""
                if not v_str:
                    v_str = "Customer"
                params.append({
                    "type": "text",
                    "text": v_str
                })
            if params:
                components.append({
                    "type": "body",
                    "parameters": params
                })

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": language_code
                }
            }
        }

        if components:
            payload["template"]["components"] = components

        request_params = None
        if self._app_secret:
            request_params = {
                "appsecret_proof": generate_appsecret_proof(self.access_token, self._app_secret)
            }

        try:
            proof_tag = " [appsecret_proof]" if request_params else ""
            logger.info(f"📤 [META WHATSAPP DISPATCH] Sending '{template_name}' ({language_code}) to {clean_phone}{proof_tag}...")
            resp = requests.post(
                self.base_url,
                params=request_params,
                json=payload,
                headers=headers,
                timeout=timeout,
            )
            resp_data = resp.json() if resp.content else {}

            if resp.status_code in (200, 201) and "messages" in resp_data:
                msg_id = resp_data["messages"][0].get("id", "")
                logger.info(f"✅ [META WHATSAPP SUCCESS] Sent to {clean_phone} | Message ID: {msg_id}")
                return {
                    "success": True,
                    "status_code": resp.status_code,
                    "message_id": msg_id,
                    "response": resp_data,
                    "payload_sent": payload
                }
            else:
                err_detail = resp_data.get("error", {})
                err_msg = err_detail.get("message") or resp.text
                logger.error(f"❌ [META WHATSAPP ERROR] HTTP {resp.status_code} - {err_msg}")
                return {
                    "success": False,
                    "status_code": resp.status_code,
                    "error": err_msg,
                    "response": resp_data,
                    "payload_sent": payload
                }

        except requests.exceptions.Timeout:
            err_msg = f"Meta API timeout after {timeout}s"
            logger.error(f"⏳ [META WHATSAPP TIMEOUT] {err_msg}")
            return {
                "success": False,
                "status_code": 408,
                "error": err_msg,
                "payload_sent": payload
            }
        except Exception as e:
            safe_err = re.sub(r"appsecret_proof=[^&\s'\"]+", "appsecret_proof=[REDACTED]", str(e))
            if self.access_token and self.access_token in safe_err:
                safe_err = safe_err.replace(self.access_token, "[REDACTED_TOKEN]")
            logger.error(f"❌ [META WHATSAPP EXCEPTION]: {safe_err}")
            return {
                "success": False,
                "status_code": 500,
                "error": safe_err,
                "payload_sent": payload
            }

