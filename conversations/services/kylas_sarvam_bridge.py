import os
import time
import logging
import requests

logger = logging.getLogger(__name__)

_SARVAM_RATE_LIMITED_UNTIL = 0

# Kylas CRM Configuration
KYLAS_API_BASE_URL = os.getenv("KYLAS_API_BASE_URL", "https://api.kylas.io/v1")
KYLAS_API_KEY = os.getenv("KYLAS_API_KEY", "")

# Sarvam AI Agent (Samvaad) Configuration
SARVAM_API_BASE_URL = os.getenv("SARVAM_API_BASE_URL", "https://apps.sarvam.ai")
SARVAM_AGENT_API_KEY = os.getenv("SARVAM_AGENT_API_KEY") or "sk_samvaad_9oozxe0h_jqecMJbqT5yaD6gvE4fLPRlO"
SARVAM_AGENT_ID = os.getenv("SARVAM_AGENT_ID") or "iiiEM---Rec-136dc7be-adb6"
SARVAM_ORG_ID = os.getenv("SARVAM_ORG_ID") or "01a03cbf-1bf4-70f0-995f-854d6d2dd105"
SARVAM_WORKSPACE_ID = os.getenv("SARVAM_WORKSPACE_ID") or "01a03cbf-1bfb-770a-bb91-06baeec9d28e"

# Webhook Domain
MY_PUBLIC_DOMAIN = os.getenv("MY_PUBLIC_DOMAIN", "https://unprecious-waltraud-nasological.ngrok-free.dev")


def get_kylas_api_key():
    k = os.getenv("KYLAS_API_KEY", "")
    if not k:
        try:
            from dotenv import dotenv_values
            env_dict = dotenv_values()
            k = env_dict.get("KYLAS_API_KEY", "")
        except Exception:
            pass
    return k.strip() if k else ""


def normalize_phone_e164(raw_val, dial_code=""):
    """
    Cleans and normalizes any phone number input (handling spaces, hyphens, parentheses,
    leading 0s, 00 prefixes, or duplicated +91/91 country codes) into valid E.164 format.
    Returns (normalized_phone_or_None, error_reason_or_None).
    """
    if raw_val is None:
        return None, "Phone number is missing"
    val_str = str(raw_val).strip()
    if not val_str or val_str.lower() in ("none", "null", "nan"):
        return None, "Phone number is empty"

    dc_digits = "".join(ch for ch in str(dial_code or "") if ch.isdigit())
    has_plus_in_val = val_str.startswith("+")
    val_digits = "".join(ch for ch in val_str if ch.isdigit())

    if not val_digits:
        return None, f"No digits found in phone '{val_str}'"

    # Handle international 00 prefix (e.g. 00919876543210 -> +919876543210)
    if val_digits.startswith("00") and len(val_digits) > 10:
        val_digits = val_digits[2:]
        has_plus_in_val = True

    if has_plus_in_val:
        # Fix accidental +910XXXXXXXXXX (13 digits with trunk 0 after 91)
        if val_digits.startswith("910") and len(val_digits) == 13:
            val_digits = "91" + val_digits[3:]
        full_digits = val_digits
    elif dc_digits:
        local_digits = val_digits.lstrip("0")
        if dc_digits == "91":
            # Only treat as already having country code if 12 digits starting with 91
            # (protects valid 10-digit Indian numbers starting with 91, e.g. 9104142402)
            if local_digits.startswith("91") and len(local_digits) == 12:
                full_digits = local_digits
            else:
                full_digits = f"91{local_digits}"
        else:
            if local_digits.startswith(dc_digits) and len(local_digits) >= len(dc_digits) + 9:
                full_digits = local_digits
            else:
                full_digits = f"{dc_digits}{local_digits}"
    else:
        stripped = val_digits.lstrip("0")
        if len(stripped) == 10:
            full_digits = f"91{stripped}"
        elif stripped.startswith("91") and len(stripped) == 12:
            full_digits = stripped
        else:
            full_digits = stripped

    if len(full_digits) < 10 or len(full_digits) > 15:
        return None, f"Invalid phone length ({len(full_digits)} digits) for raw input '{val_str}'"

    return f"+{full_digits}", None


class KylasService:
    """
    Service class for interacting with Kylas CRM REST APIs.
    Dispatches post-call details (outcome, duration, recording, notes)
    to https://api.kylas.io/v1/call-logs/
    """

    @staticmethod
    def format_to_kylas_utc_iso(dt_or_str):
        """
        Kylas CRM expects call startTime in true UTC with ISO-8601 format (e.g. 2026-11-19T06:06:21.000Z).
        Kylas dashboard then adds +05:30 based on user's Asia/Calcutta timezone to display IST.
        Since Sarvam call_start_time and local call records are in IST (UTC+05:30),
        we convert IST -> UTC so Kylas dashboard displays the EXACT correct Indian time!
        """
        from datetime import datetime, timezone as py_tz
        from zoneinfo import ZoneInfo
        ist = ZoneInfo("Asia/Kolkata")

        if not dt_or_str:
            return datetime.now(py_tz.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        if isinstance(dt_or_str, datetime):
            dt_aware = dt_or_str.replace(tzinfo=ist) if dt_or_str.tzinfo is None else dt_or_str
            return dt_aware.astimezone(py_tz.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        try:
            s = str(dt_or_str).strip()
            # If string already has a bogus 'Z' from prior formatting, strip it to extract the wall-clock time
            if s.endswith(".000Z"):
                s = s[:-5]
            elif s.endswith("Z"):
                s = s[:-1]
            from dateutil.parser import parse as parse_date
            parsed = parse_date(s)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=ist)
            return parsed.astimezone(py_tz.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        except Exception:
            return datetime.now(py_tz.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    @staticmethod
    def get_headers(api_key=None):
        key = api_key or get_kylas_api_key()
        return {
            "api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    @classmethod
    def log_call_activity(cls, lead_id, phone_number, cdr_data: dict, recording_url: str = None, api_key: str = None, duration_seconds: float = None, start_time: str = None):
        """
        Creates a Call Log in Kylas CRM under the specified Lead ID.
        Endpoint: POST https://api.kylas.io/v1/call-logs/
        """
        key = api_key or get_kylas_api_key()
        if not key:
            logger.warning("⚠️ [KYLAS CRM] KYLAS_API_KEY not found in environment. Skipping call log dispatch.")
            return {"status": "error", "message": "KYLAS_API_KEY not set in .env"}

        try:
            # 1. Comprehensive Duration Extraction (from rec or all possible Sarvam CDR fields)
            dur = duration_seconds
            if dur is None or dur == 0:
                dur = (
                    cdr_data.get("call_duration_seconds")
                    or cdr_data.get("duration")
                    or cdr_data.get("duration_seconds")
                    or cdr_data.get("call_duration")
                    or cdr_data.get("call_length")
                    or (cdr_data.get("call") or {}).get("duration")
                    or (cdr_data.get("call") or {}).get("call_length")
                    or (cdr_data.get("metadata") or {}).get("duration_in_seconds")
                    or (cdr_data.get("analytics") or {}).get("duration_in_seconds")
                )

            # Check timestamp difference if duration not found directly
            if not dur:
                st_val = cdr_data.get("call_start_time") or cdr_data.get("start_time")
                en_val = cdr_data.get("call_end_time") or cdr_data.get("end_time")
                if st_val and en_val:
                    try:
                        from dateutil.parser import parse as parse_date
                        t_diff = (parse_date(str(en_val)) - parse_date(str(st_val))).total_seconds()
                        if t_diff > 0:
                            dur = t_diff
                    except Exception:
                        pass

            # Check conversational transcript as safety net
            if not dur:
                transcript_obj = cdr_data.get("call_transcript") or cdr_data.get("transcript") or cdr_data.get("conversation_log")
                if isinstance(transcript_obj, list) and len(transcript_obj) >= 2:
                    dur = len(transcript_obj) * 7.0

            try:
                duration_int = int(float(dur or 0))
            except Exception:
                duration_int = 0

            # 2. Determine outcome for Kylas outgoing call:
            # RULE: If duration > 0, it is ALWAYS mapped as an Answered call ("connected")!
            raw_outcome = str(cdr_data.get("call_outcome") or cdr_data.get("status") or "").lower()
            if duration_int > 0:
                outcome = "connected"
            elif "busy" in raw_outcome:
                outcome = "busy"
            elif "reject" in raw_outcome or "decline" in raw_outcome:
                outcome = "rejected"
            else:
                outcome = "no_answer"

            # 3. Format start time in true UTC ISO-8601 (converts IST to UTC so Kylas dashboard displays correct Indian Time)
            raw_st = start_time or cdr_data.get("call_start_time") or cdr_data.get("start_time")
            st = cls.format_to_kylas_utc_iso(raw_st)

            # 4. Clean phone number
            clean_phone = "".join(filter(str.isdigit, str(phone_number or "")))
            if len(clean_phone) > 10:
                clean_phone = clean_phone[-10:]

            # 5. Build rich notes from AI summary & lead evaluation
            notes = []
            call_sum = str(cdr_data.get("call_summary") or "").strip()
            if call_sum:
                notes.append({"description": f"AI Summary: {call_sum}"})

            meta_details = []
            if cdr_data.get("call_outcome"):
                meta_details.append(f"Outcome: {cdr_data.get('call_outcome')}")
            if cdr_data.get("lead_temperature"):
                meta_details.append(f"Temperature: {cdr_data.get('lead_temperature')}")
            if cdr_data.get("lead_stage"):
                meta_details.append(f"Stage: {cdr_data.get('lead_stage')}")
            if cdr_data.get("caller_sentiment"):
                meta_details.append(f"Sentiment: {cdr_data.get('caller_sentiment')}")
            if cdr_data.get("plan_interest"):
                meta_details.append(f"Interest: {cdr_data.get('plan_interest')}")
            if meta_details:
                notes.append({"description": " | ".join(meta_details)})

            if not notes:
                notes.append({"description": "AI Outbound Voice Call Completed."})

            payload = {
                "outcome": outcome,
                "startTime": st,
                "phoneNumber": clean_phone,
                "callType": "outgoing",
                "duration": str(duration_int),
                "notes": notes,
                "relatedTo": {
                    "id": int(lead_id),
                    "entity": "lead",
                    "phoneNumber": clean_phone
                }
            }

            # 6. Audio recording object (ONLY attach if valid remote URL exists, to avoid Kylas 500 error on empty string)
            clean_rec_url = str(recording_url or cdr_data.get("recording_url") or cdr_data.get("audio_url") or "").strip()
            if clean_rec_url and clean_rec_url.startswith("http"):
                interaction_id = str(cdr_data.get("interaction_id") or "call").replace("/", "_")
                payload["callRecording"] = {
                    "fileName": f"call_{interaction_id}.mp3",
                    "url": clean_rec_url
                }

            url = f"{KYLAS_API_BASE_URL.rstrip('/')}/call-logs/"
            headers = {
                "api-key": key,
                "Content-Type": "application/json",
                "Accept": "application/json"
            }

            logger.info(f"📤 [KYLAS CRM] Sending Call Log for Lead #{lead_id} to {url}...")
            resp = requests.post(url, json=payload, headers=headers, timeout=12)

            if resp.status_code in [200, 201]:
                logger.info(f"✅ [KYLAS CRM] Successfully logged call for Lead #{lead_id} (Status {resp.status_code})")
                # Automatically sync Lead Temperature (Hot/Warm/Cold) using the exact same value written in notes
                temp_res = None
                lead_temp_val = cdr_data.get("lead_temperature") or (cdr_data.get("analytics") or {}).get("lead_temperature")
                if lead_temp_val:
                    temp_res = cls.update_lead_temperature(lead_id=lead_id, temperature=lead_temp_val, api_key=key)
                return {
                    "status": "success",
                    "code": resp.status_code,
                    "data": resp.json() if resp.text else {},
                    "temperature_sync": temp_res,
                }
            else:
                extra_hint = ""
                if resp.status_code == 422:
                    if "02003002" in resp.text:
                        extra_hint = f" -> Lead #{lead_id} does not exist in Kylas CRM (deleted, merged, or wrong tenant)."
                    elif "02003003" in resp.text:
                        extra_hint = f" -> Phone number '{clean_phone}' does not match Lead #{lead_id} in Kylas CRM."
                logger.error(f"❌ [KYLAS CRM ERROR]: HTTP {resp.status_code} - {resp.text}{extra_hint}")
                return {"status": "error", "code": resp.status_code, "response": resp.text, "hint": extra_hint.strip()}

        except Exception as e:
            logger.error(f"❌ [KYLAS CRM EXCEPTION]: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}

    KYLAS_TEMP_MAP = {
        "hot": 1444375,
        "warm": 1444376,
        "cold": 1444377,
    }

    @classmethod
    def update_lead_temperature(cls, lead_id: int, temperature: str, api_key: str = None):
        """
        Updates the Lead Temperature (internally named 'companyEmployees' in Kylas CRM).
        IDs:
            HOT  -> 1444375
            WARM -> 1444376
            COLD -> 1444377

        Strategy (prevents Kylas HTTP 400 code '000000' workflow race-condition & read-only field errors):
          1. Primary: Surgical RFC 6902 JSON Patch (PATCH /v1/leads/{id}/ with application/json-patch+json)
             updating ONLY /companyEmployees so it never conflicts with Kylas workflows or read-only fields.
          2. Fallback: Clean GET + PUT /v1/leads/{id}/ with all read-only/system fields stripped.
          3. Auto-Retry: If Kylas returns transient HTTP 400 (code 000000) / 409 / 5xx right after a Call Log
             triggers a Kylas internal workflow (e.g. 'Pipeline Stage Move Assigned'), wait 1.5s and retry cleanly.
        """
        if not lead_id or not temperature:
            return {"status": "skipped", "message": "Missing lead_id or temperature"}

        temp_str = str(temperature).strip().lower()
        temp_id = cls.KYLAS_TEMP_MAP.get(temp_str)
        if not temp_id:
            if "hot" in temp_str:
                temp_id = cls.KYLAS_TEMP_MAP["hot"]
                temperature = "Hot"
            elif "warm" in temp_str:
                temp_id = cls.KYLAS_TEMP_MAP["warm"]
                temperature = "Warm"
            elif "cold" in temp_str:
                temp_id = cls.KYLAS_TEMP_MAP["cold"]
                temperature = "Cold"

        if not temp_id:
            logger.info(f"ℹ️ [KYLAS CRM] Skipping temperature update: '{temperature}' not in (hot, warm, cold).")
            return {"status": "skipped", "message": f"Unknown temperature '{temperature}'"}

        key = api_key or get_kylas_api_key()
        if not key:
            return {"status": "error", "message": "KYLAS_API_KEY not set"}

        url = f"{KYLAS_API_BASE_URL.rstrip('/')}/leads/{lead_id}/"
        patch_headers = {
            "api-key": key,
            "Content-Type": "application/json-patch+json",
            "Accept": "application/json",
        }
        readonly_fields = [
            "id", "createdAt", "updatedAt", "createdBy", "updatedBy", "recordActions",
            "metaData", "latestActivityCreatedAt", "createdViaId", "createdViaName",
            "createdViaType", "updatedViaId", "updatedViaName", "updatedViaType",
            "score", "aging", "actualClosureDate", "taskDueOn", "meetingScheduledOn",
            "convertedAt", "convertedBy", "conversionAssociation", "conversionAssociations",
            "isNew", "importedBy",
        ]

        def _try_json_patch():
            # RFC 6902 'add' sets or replaces /companyEmployees cleanly even when previously null/absent
            patch_payload = [{"op": "add", "path": "/companyEmployees", "value": temp_id}]
            r = requests.patch(url, json=patch_payload, headers=patch_headers, timeout=10)
            if r.status_code in (400, 422):
                # Also try 'replace' in case endpoint requires replace when key exists
                r2 = requests.patch(
                    url,
                    json=[{"op": "replace", "path": "/companyEmployees", "value": temp_id}],
                    headers=patch_headers,
                    timeout=10,
                )
                if r2.status_code in (200, 201):
                    return r2
            return r

        def _try_clean_put():
            get_resp = requests.get(url, headers=cls.get_headers(key), timeout=8)
            if get_resp.status_code != 200:
                return get_resp
            lead_data = get_resp.json()
            for rf in readonly_fields:
                lead_data.pop(rf, None)
            # Remove any null-only keys that Kylas rejects on PUT
            lead_data = {k: v for k, v in lead_data.items() if v is not None}
            lead_data["companyEmployees"] = temp_id
            return requests.put(url, json=lead_data, headers=cls.get_headers(key), timeout=10)

        try:
            logger.info(f"📤 [KYLAS CRM] Updating Lead #{lead_id} Temperature to '{temperature}' (companyEmployees: {temp_id})...")
            last_resp = None

            for attempt in range(1, 3):
                # 1. Try surgical PATCH first (does not overwrite workflow-updated fields)
                resp = _try_json_patch()
                last_resp = resp
                if resp.status_code in (200, 201):
                    logger.info(
                        f"✅ [KYLAS CRM] Successfully updated Lead #{lead_id} Temperature to '{temperature}' "
                        f"(ID: {temp_id}) via PATCH (attempt {attempt})"
                    )
                    return {"status": "success", "temperature": temperature, "temp_id": temp_id, "method": "PATCH"}

                # Stop immediately if lead doesn't exist (404) or auth error (401/403)
                if resp.status_code in (401, 403, 404):
                    break

                # 2. Fallback to clean GET + PUT
                put_resp = _try_clean_put()
                last_resp = put_resp
                if put_resp.status_code in (200, 201):
                    logger.info(
                        f"✅ [KYLAS CRM] Successfully updated Lead #{lead_id} Temperature to '{temperature}' "
                        f"(ID: {temp_id}) via PUT (attempt {attempt})"
                    )
                    return {"status": "success", "temperature": temperature, "temp_id": temp_id, "method": "PUT"}

                if put_resp.status_code in (401, 403, 404):
                    break

                # 3. Transient Kylas workflow lock / 000000 race condition -> brief wait & retry once
                if attempt < 2 and (put_resp.status_code in (400, 409, 429, 500, 502, 503, 504)):
                    logger.warning(
                        f"⚠️ [KYLAS CRM TEMP UPDATE]: HTTP {put_resp.status_code} on Lead #{lead_id} "
                        f"(possible Kylas workflow lock right after Call Log). Retrying in 1.5s..."
                    )
                    time.sleep(1.5)

            code = last_resp.status_code if last_resp is not None else 0
            body = last_resp.text if last_resp is not None else ""
            logger.error(f"❌ [KYLAS CRM TEMP UPDATE ERROR]: HTTP {code} - {body}")
            return {"status": "error", "code": code, "response": body}
        except Exception as e:
            logger.error(f"❌ [KYLAS CRM TEMP UPDATE EXCEPTION]: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}

    @classmethod
    def update_lead_status(cls, lead_id: int, stage_id: str = None, custom_fields: dict = None):
        """Updates lead stage or custom fields in Kylas CRM."""
        key = os.getenv("KYLAS_API_KEY", "")
        if not key:
            return {"status": "error", "message": "KYLAS_API_KEY not set in .env"}
        try:
            url = f"{KYLAS_API_BASE_URL.rstrip('/')}/leads/{lead_id}/"
            payload = {}
            if stage_id:
                payload["stageId"] = stage_id
            if custom_fields:
                payload["customFieldValues"] = custom_fields
            resp = requests.put(url, json=payload, headers=cls.get_headers(key), timeout=10)
            return {"status": "success", "code": resp.status_code}
        except Exception as e:
            return {"status": "error", "message": str(e)}



SARVAM_CONNECTION_ID = os.getenv("SARVAM_CONNECTION_ID", "b2c7589b-ba-50612cf7-e15f")
SARVAM_AGENT_PHONE_NUMBER = os.getenv("SARVAM_AGENT_PHONE_NUMBER", "+917971414121")


class SarvamAgentService:
    """
    Service class for initiating outbound calls and fetching analytics via Sarvam AI Agent platform.
    All methods accept an optional `sarvam_agent` (SarvamAgent DB model instance).
    When provided, its credentials override the global .env defaults — enabling multi-agent support.
    """

    @classmethod
    def _creds(cls, sarvam_agent=None):
        """Returns (org_id, workspace_id, app_id, api_key, connection_id, agent_phone, domain) for the given agent."""
        if sarvam_agent:
            return (
                sarvam_agent.org_id,
                sarvam_agent.workspace_id,
                sarvam_agent.app_id,
                sarvam_agent.api_key,
                sarvam_agent.connection_id,
                sarvam_agent.agent_phone,
                sarvam_agent.webhook_domain or MY_PUBLIC_DOMAIN,
            )
        return (
            SARVAM_ORG_ID,
            SARVAM_WORKSPACE_ID,
            SARVAM_AGENT_ID,
            SARVAM_AGENT_API_KEY,
            SARVAM_CONNECTION_ID,
            SARVAM_AGENT_PHONE_NUMBER,
            MY_PUBLIC_DOMAIN,
        )

    @classmethod
    def get_agent_headers(cls, api_key=None):
        key = api_key or SARVAM_AGENT_API_KEY
        return {
            "X-API-Key": key,
            "api-subscription-key": key,
            "Content-Type": "application/json"
        }

    @classmethod
    def trigger_outbound_call(cls, phone_number: str, lead_id: int = 0, customer_name: str = "", language: str = None, context: dict = None, sarvam_agent=None, extra_variables: dict = None, campaign_id: int = None, app_overrides: dict = None):
        """
        Triggers an outbound voice call from Sarvam AI Agent to the target phone number.
        If `sarvam_agent` (SarvamAgent instance) is provided, its credentials are used;
        otherwise falls back to global .env configuration.
        Accepts optional `extra_variables` (e.g. {"car_model": "Scorpio-N", "city": "Ahmedabad"})
        which are dynamically passed to Sarvam agent prompt variables.
        If `campaign_id` is passed, it is embedded into the CDR webhook URL for 100% campaign traceability.
        """
        if sarvam_agent and getattr(sarvam_agent, "is_minutes_exhausted", False):
            logger.warning(f"🛑 [MINUTES EXHAUSTED]: Agent '{sarvam_agent.name}' has 0 remaining call minutes ({sarvam_agent.remaining_minutes}m left). Call blocked.")
            return {
                "status": "error",
                "code": "MINUTES_EXHAUSTED",
                "error": "Call minutes limit reached for this agent. To continue service, please add minutes.",
                "message": "Call minutes limit reached for this agent. To continue service, please add minutes.",
                "remaining_minutes": 0,
            }

        org_id, workspace_id, app_id, api_key, connection_id, agent_phone, domain = cls._creds(sarvam_agent)

        if not api_key:
            logger.warning("⚠️ SARVAM_AGENT_API_KEY is missing. Call trigger logged in simulation mode.")
            print(f"📱 [SIMULATED CALL TRIGGER]: Sarvam AI calling {phone_number} (Lead #{lead_id}) in language {language}")
            return {"status": "simulated", "phone_number": phone_number, "lead_id": lead_id}

        url = f"{SARVAM_API_BASE_URL}/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds"
        
        # Build canonical webhook callback URL without duplicate paths or trailing whitespace
        clean_domain = str(domain or "").strip()
        for suffix in ["/api/webhook/sarvam/cdr/", "/api/webhook/sarvam/cdr", "/api/webhook/sarvam/", "/api/webhook/sarvam", "/"]:
            if clean_domain.endswith(suffix):
                clean_domain = clean_domain[:-len(suffix)]
        clean_domain = clean_domain.strip().rstrip("/")
        if clean_domain and not clean_domain.startswith("http://") and not clean_domain.startswith("https://"):
            clean_domain = f"https://{clean_domain}"
        callback_url = f"{clean_domain}/api/webhook/sarvam/cdr/" if clean_domain else ""
        if callback_url:
            params = ["call_type=outbound"]
            if campaign_id:
                params.append(f"campaign_id={campaign_id}")
            if lead_id:
                params.append(f"record_id={lead_id}")
            callback_url = f"{callback_url}?{'&'.join(params)}"

        # Ensure phone number is cleanly E.164 formatted (strips spaces/dashes/leading 0/duplicate 91)
        normalized_phone, norm_err = normalize_phone_e164(phone_number)
        if normalized_phone:
            formatted_phone = normalized_phone
        else:
            formatted_phone = str(phone_number).strip()
            if not formatted_phone.startswith("+"):
                if len(formatted_phone) == 10:
                    formatted_phone = f"+91{formatted_phone}"
                elif formatted_phone:
                    formatted_phone = f"+{formatted_phone}"

        customer_name = str(customer_name or "").strip()
        if not customer_name or customer_name.lower() in ["nan", "none", "null"]:
            customer_name = "Valued Customer"

        # Base variable standard in Sarvam
        agent_vars = {
            "user_name": customer_name,
        }

        # Inject all dynamic columns from the uploaded spreadsheet
        if extra_variables and isinstance(extra_variables, dict):
            for k, v in extra_variables.items():
                if v is not None and str(v).strip() != "" and str(v).lower() not in ["nan", "none", "null"]:
                    k_str = str(k).strip()
                    v_str = str(v).strip()
                    agent_vars[k_str] = v_str

        # Automotive alias helpers: map car_name, model, or car to car_model automatically
        if "car_name" in agent_vars and "car_model" not in agent_vars:
            agent_vars["car_model"] = agent_vars["car_name"]
        if "model" in agent_vars and "car_model" not in agent_vars:
            agent_vars["car_model"] = agent_vars["model"]
        if "car" in agent_vars and "car_model" not in agent_vars:
            agent_vars["car_model"] = agent_vars["car"]

        # Car Number alias helpers: map car_num, registration_number, vehicle_number, etc. to car_number
        for num_alias in ["car_num", "registration_number", "reg_number", "vehicle_number", "car_no", "car_no.", "plate_number"]:
            if num_alias in agent_vars and "car_number" not in agent_vars:
                agent_vars["car_number"] = agent_vars[num_alias]

        # Inject campaign_id into agent_variables so Sarvam agent receives and can return it in CDR
        if campaign_id:
            agent_vars["campaign_id"] = str(campaign_id)

        # Check if this SarvamAgent has an active pinned commit/version mapping in Django Admin
        pinned_version = None
        if sarvam_agent:
            try:
                from conversations.models import SarvamAgentVersionMapping
                pinned_version = SarvamAgentVersionMapping.get_pinned_version(sarvam_agent)
            except Exception as ver_err:
                logger.warning(f"⚠️ [SARVAM VERSION PIN LOOKUP WARNING]: {ver_err}")

        app_config = {
            "app_id": app_id,
            "connection_config": {
                "connection_id": connection_id,
                "agent_phone_number": agent_phone
            },
            "agent_variables": agent_vars,
            "webhook_config": {
                "url": callback_url
            }
        }
        if pinned_version is not None:
            app_config["app_version"] = int(pinned_version)
            logger.info(f"📌 [SARVAM VERSION PIN]: Agent '{sarvam_agent.name}' -> using pinned commit version {pinned_version}")
        else:
            app_config["version_filter"] = "latest"

        payload = {
            "app_config": app_config,
            "user_config": {
                "user_phone_number": formatted_phone
            }
        }

        # Inject app_overrides (e.g. {"initial_language_name": "Kannada"}) if provided (for React API trigger)
        if app_overrides and isinstance(app_overrides, dict):
            payload["app_config"]["app_overrides"] = app_overrides

        try:
            print(f"📤 [SARVAM API PAYLOAD SENT] to {formatted_phone}: user_name='{customer_name}' | agent_vars={agent_vars} | app_overrides={payload['app_config'].get('app_overrides')}")

            def _post_with_transient_retry(req_payload, max_attempts=3):
                """Posts to Sarvam API with automatic short retry on transient 429/5xx/network errors."""
                last_resp = None
                last_exc = None
                attempts_made = 0
                for attempt_idx in range(1, max_attempts + 1):
                    attempts_made = attempt_idx
                    try:
                        resp = requests.post(
                            url,
                            headers=cls.get_agent_headers(api_key),
                            json=req_payload,
                            timeout=12,
                        )
                        last_resp = resp
                        if resp.status_code in (429, 500, 502, 503, 504) and attempt_idx < max_attempts:
                            wait_sec = 1.0 if attempt_idx == 1 else 2.5
                            logger.warning(
                                f"⚠️ [SARVAM API TRANSIENT HTTP {resp.status_code}] for {formatted_phone} "
                                f"(attempt {attempt_idx}/{max_attempts}). Retrying in {wait_sec}s..."
                            )
                            time.sleep(wait_sec)
                            continue
                        return resp, attempts_made
                    except requests.exceptions.RequestException as req_exc:
                        last_exc = req_exc
                        if attempt_idx < max_attempts:
                            wait_sec = 1.0 if attempt_idx == 1 else 2.5
                            logger.warning(
                                f"⚠️ [SARVAM API NETWORK/TIMEOUT] for {formatted_phone}: {req_exc} "
                                f"(attempt {attempt_idx}/{max_attempts}). Retrying in {wait_sec}s..."
                            )
                            time.sleep(wait_sec)
                            continue
                        raise
                if last_exc and last_resp is None:
                    raise last_exc
                return last_resp, attempts_made

            response, attempts_used = _post_with_transient_retry(payload)

            # Self-healing fallback 1: If Sarvam rejects undeclared variables with 422,
            # parse the rejected variable names and retry with ONLY the valid variables kept!
            if response.status_code == 422:
                logger.warning(f"⚠️ [SARVAM AGENT API 422]: App '{app_id}' rejected variables {agent_vars} (Body: {response.text})")

                # Parse rejected keys from Sarvam error response:
                # E.g.: "Agent variables '{'store_name', 'car_name'}' not found in agent variables of app..."
                rejected_keys = set()
                try:
                    import re
                    match = re.search(r"Agent variables '\{([^}]+)\}'", response.text)
                    if match:
                        raw_keys = match.group(1)
                        rejected_keys = {k.strip().strip("'\"") for k in raw_keys.split(",") if k.strip()}
                except Exception as parse_err:
                    logger.debug(f"Could not parse rejected keys from Sarvam 422 response: {parse_err}")

                if rejected_keys:
                    cleaned_vars = {k: v for k, v in agent_vars.items() if k not in rejected_keys}
                    if cleaned_vars and cleaned_vars != agent_vars:
                        logger.info(f"🔄 Retrying Sarvam API with filtered variables (removed rejected {rejected_keys}): {cleaned_vars}")
                        retry_payload = dict(payload)
                        retry_payload["app_config"] = dict(payload["app_config"])
                        retry_payload["app_config"]["agent_variables"] = cleaned_vars
                        response, _ = _post_with_transient_retry(retry_payload, max_attempts=2)

                # Fallback: If 422 still persists and app_overrides was included, retry without app_overrides
                if response.status_code == 422 and "app_overrides" in payload.get("app_config", {}):
                    logger.warning(f"⚠️ [SARVAM AGENT API 422]: App '{app_id}' rejected app_overrides. Retrying without app_overrides...")
                    no_overrides_payload = dict(payload)
                    no_overrides_payload["app_config"] = dict(payload["app_config"])
                    no_overrides_payload["app_config"].pop("app_overrides", None)
                    response, _ = _post_with_transient_retry(no_overrides_payload, max_attempts=2)

                # Self-healing fallback 2: If still 422 or parsing failed, retry with user_name only
                if response.status_code == 422:
                    logger.warning(f"⚠️ [SARVAM AGENT API 422]: App '{app_id}' still rejected. Retrying with user_name only...")
                    fallback_payload = dict(payload)
                    fallback_payload["app_config"] = dict(payload["app_config"])
                    fallback_payload["app_config"].pop("app_overrides", None)
                    fallback_payload["app_config"]["agent_variables"] = {"user_name": customer_name}
                    response, _ = _post_with_transient_retry(fallback_payload, max_attempts=2)

                # Self-healing fallback 3: If STILL 422, retry with empty agent_variables {}
                if response.status_code == 422:
                    logger.warning(f"⚠️ [SARVAM AGENT API 422]: App '{app_id}' rejected user_name. Retrying with empty agent_variables...")
                    empty_payload = dict(payload)
                    empty_payload["app_config"] = dict(payload["app_config"])
                    empty_payload["app_config"].pop("app_overrides", None)
                    empty_payload["app_config"]["agent_variables"] = {}
                    response, _ = _post_with_transient_retry(empty_payload, max_attempts=2)

            logger.info(f"✅ [SARVAM AGENT API] Call initiated for {formatted_phone} via agent '{sarvam_agent.name if sarvam_agent else 'default'}'. Status: {response.status_code}")
            print(f"📥 [SARVAM AGENT API RESPONSE]: Status {response.status_code} | Body: {response.text}")

            try:
                parsed_resp = response.json()
                if not isinstance(parsed_resp, dict):
                    parsed_resp = {"raw": parsed_resp}
            except Exception:
                parsed_resp = {"raw_body": (response.text or "")[:500]}

            parsed_resp["_http_status"] = response.status_code
            parsed_resp["_attempts"] = attempts_used
            if response.status_code >= 400 and "error" not in parsed_resp:
                parsed_resp["error"] = (
                    parsed_resp.get("message")
                    or parsed_resp.get("detail")
                    or f"HTTP {response.status_code}: {(response.text or '')[:300]}"
                )
            return parsed_resp
        except Exception as e:
            logger.error(f"❌ [SARVAM AGENT API ERROR] Failed to trigger call for {formatted_phone}: {e}")
            return {"error": str(e), "_http_status": 0, "_attempts": 3}

    @classmethod
    def list_interactions(cls, start_datetime: str = None, end_datetime: str = None, page_size: int = 100, sarvam_agent=None):
        """
        Lists all interactions from Sarvam AI Analytics API.
        Accepts optional sarvam_agent for multi-agent credential switching.
        """
        from datetime import datetime, timedelta
        org_id, workspace_id, app_id, api_key, _, _, _ = cls._creds(sarvam_agent)

        if not (org_id and workspace_id and app_id and api_key):
            return {"error": "Missing Sarvam credentials"}

        headers = {"X-API-Key": api_key}
        now = datetime.utcnow()
        start_dt = start_datetime or (now - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
        end_dt = end_datetime or now.strftime("%Y-%m-%dT23:59:59Z")

        url = f"{SARVAM_API_BASE_URL}/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/interactions"
        all_items = []
        offset = 0
        limit = min(page_size, 50)

        try:
            while True:
                params = {
                    "start_datetime": start_dt,
                    "end_datetime": end_dt,
                    "offset": offset,
                    "limit": limit
                }
                res = requests.get(url, headers=headers, params=params, timeout=15)
                if not res.content or res.status_code != 200:
                    break
                try:
                    data = res.json()
                except Exception:
                    logger.warning(f"⚠️ [SARVAM INTERACTIONS API]: Non-JSON response: {res.text[:300]}")
                    break

                items = data.get("items") or data.get("interactions") or data.get("data") or []
                if isinstance(data, list):
                    items = data

                all_items.extend(items)
                logger.info(f"📋 [SARVAM SYNC] Fetched {len(items)} interactions at offset {offset} (total so far: {len(all_items)})")

                total_avail = data.get("total", len(all_items)) if isinstance(data, dict) else len(all_items)
                next_uri = data.get("next_page_uri") if isinstance(data, dict) else None
                if not items or len(all_items) >= total_avail or not next_uri:
                    break
                offset += len(items)

            return {"items": all_items, "total": len(all_items)}
        except Exception as e:
            logger.error(f"❌ [SARVAM INTERACTIONS LIST ERROR]: {e}")
            return {"error": str(e)}

    @classmethod
    def sync_all_interactions(cls, days: int = 30, sarvam_agent=None):
        """
        Full sync: fetches ALL interactions from Sarvam Analytics API for the last N days,
        then fetches transcript + recording for each, and upserts into local SarvamCallRecord.
        Returns a summary dict with counts.
        Accepts optional sarvam_agent for multi-agent support.
        """
        from conversations.models import SarvamCallRecord
        from datetime import datetime, timedelta
        from dateutil import parser as dateutil_parser
        from django.db.models import Q

        logger.info(f"🔄 [SARVAM FULL SYNC] Starting sync for last {days} days...")
        now = datetime.utcnow()
        start_dt = (now - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")
        end_dt = now.strftime("%Y-%m-%dT23:59:59Z")

        result = cls.list_interactions(start_datetime=start_dt, end_datetime=end_dt, sarvam_agent=sarvam_agent)
        if "error" in result:
            return {"error": result["error"], "synced": 0}

        interactions = result.get("items", [])
        logger.info(f"📋 [SARVAM FULL SYNC] Found {len(interactions)} total interactions to sync")

        synced = 0
        skipped = 0
        errors = 0

        for item in interactions:
            try:
                # Extract fields from Sarvam's interaction list response
                interaction_id = (
                    item.get("interaction_id")
                    or item.get("id")
                    or item.get("interactionId")
                )
                if not interaction_id:
                    skipped += 1
                    continue

                attempt_id_item = (
                    item.get("job_id")
                    or item.get("jobId")
                    or item.get("attempt_id")
                    or item.get("attemptId")
                )

                # Phone number: use user_contact first! (user_identifier is a SHA hash)
                phone_raw = (
                    item.get("user_contact")
                    or item.get("user_phone_number")
                    or item.get("phone_number")
                    or "unknown"
                )
                phone_digits = "".join(filter(str.isdigit, str(phone_raw)))

                duration = float(
                    item.get("duration_in_seconds")
                    or item.get("duration")
                    or item.get("duration_seconds")
                    or item.get("durationSeconds")
                    or 0
                )
                call_type_raw = (
                    item.get("call_type")
                    or item.get("callType")
                    or item.get("type")
                    or "Live Call"
                )
                call_type = "Test Call" if "test" in str(call_type_raw).lower() else "Live Call"

                agent_vars = item.get("agent_variables", {}) or {}
                call_sum = agent_vars.get("call_summary") or {}
                final_status = call_sum.get("final_status") if isinstance(call_sum, dict) and call_sum.get("final_status") else None

                status_raw = (
                    final_status
                    or item.get("status")
                    or item.get("completion_status")
                    or "COMPLETED"
                )

                start_time_str = item.get("attempted_at") or item.get("start_datetime") or item.get("start_time") or item.get("created_at")
                start_time_obj = None
                if start_time_str:
                    try:
                        start_time_obj = dateutil_parser.parse(start_time_str)
                    except Exception:
                        pass

                # Check if record already exists in local DB
                rec = SarvamCallRecord.objects.filter(interaction_id=interaction_id).first()
                if not rec and attempt_id_item:
                    rec = SarvamCallRecord.objects.filter(attempt_id=attempt_id_item).first()
                if not rec and phone_digits:
                    # When sarvam_agent is given, scope the match to that agent's records only
                    qs = SarvamCallRecord.objects.filter(phone_number__icontains=phone_digits[-10:])
                    if sarvam_agent:
                        qs = qs.filter(sarvam_agent=sarvam_agent)
                    rec = qs.filter(Q(interaction_id__isnull=True) | Q(interaction_id="")).order_by("-created_at").first()

                # Fetch recording URL only if missing on existing record
                audio_url = item.get("audio_url") or (rec.audio_url if rec else None)
                if not audio_url and time.time() > _SARVAM_RATE_LIMITED_UNTIL:
                    audio_url = cls.fetch_interaction_recording(interaction_id=interaction_id, sarvam_agent=sarvam_agent)
                if isinstance(audio_url, dict):
                    audio_url = (
                        audio_url.get("recording_url")
                        or audio_url.get("audio_url")
                        or audio_url.get("url")
                        or None
                    )

                # Fetch transcript only if missing on existing record
                transcript_text = (rec.transcript if rec and rec.transcript else "")
                if not transcript_text and time.time() > _SARVAM_RATE_LIMITED_UNTIL:
                    transcript_res = cls.fetch_interaction_transcript(interaction_id=interaction_id, sarvam_agent=sarvam_agent)
                    if isinstance(transcript_res, list):
                        transcript_text = "\n\n".join([
                            f"{t.get('role', 'Speaker').upper()}: {t.get('text', '') or t.get('content', '')}"
                            for t in transcript_res
                        ])
                    elif isinstance(transcript_res, dict):
                        if "messages" in transcript_res:
                            msgs = transcript_res.get("messages") or []
                            transcript_text = "\n\n".join([
                                f"{m.get('role', 'Speaker').upper()}: {m.get('content', '') or m.get('text', '')}"
                                for m in msgs
                            ])
                        else:
                            transcript_text = (
                                transcript_res.get("transcript")
                                or transcript_res.get("text")
                                or transcript_res.get("raw_text")
                                or ""
                            )

                if rec:
                    rec.interaction_id = interaction_id
                    rec.duration_seconds = duration if duration > 0 else rec.duration_seconds
                    if not rec.call_type or rec.call_type in ["Live Call", "Test Call"]:
                        rec.call_type = call_type
                    rec.status = status_raw
                    if isinstance(call_sum, dict) and call_sum:
                        if not rec.summary or len(str(rec.summary)) < len(str(call_sum)):
                            rec.summary = call_sum
                    if start_time_obj:
                        rec.start_time = start_time_obj
                    if transcript_text:
                        rec.transcript = transcript_text
                    if audio_url:
                        rec.audio_url = audio_url
                    if sarvam_agent and not rec.sarvam_agent:
                        rec.sarvam_agent = sarvam_agent
                    rec.save()
                else:
                    cand_name = "—"
                    if isinstance(call_sum, dict) and call_sum.get("candidate_name"):
                        cand_name = call_sum.get("candidate_name")
                    SarvamCallRecord.objects.create(
                        sarvam_agent=sarvam_agent,
                        interaction_id=interaction_id,
                        attempt_id=attempt_id_item,
                        phone_number=phone_raw,
                        candidate_name=cand_name,
                        call_type=call_type,
                        status=status_raw,
                        duration_seconds=duration,
                        summary=call_sum if isinstance(call_sum, dict) else {},
                        start_time=start_time_obj,
                        transcript=transcript_text,
                        audio_url=audio_url if isinstance(audio_url, str) else None,
                    )
                synced += 1
                logger.info(f"✅ [SARVAM SYNC] Synced {interaction_id} | Phone: {phone_raw} | Duration: {duration}s")

            except Exception as e:
                logger.error(f"❌ [SARVAM SYNC ERROR] interaction {item}: {e}")
                errors += 1

        logger.info(f"✅ [SARVAM FULL SYNC COMPLETE] synced={synced}, skipped={skipped}, errors={errors}")
        return {"synced": synced, "skipped": skipped, "errors": errors, "total": len(interactions)}

    @classmethod
    def fetch_interaction_transcript(cls, interaction_id: str = None, start_datetime: str = None, end_datetime: str = None, sarvam_agent=None):
        """
        Fetches interaction transcript using Sarvam AI Analytics API.
        Accepts optional sarvam_agent for multi-agent credential switching.
        """
        global _SARVAM_RATE_LIMITED_UNTIL
        if time.time() < _SARVAM_RATE_LIMITED_UNTIL:
            logger.warning(f"⏳ [SARVAM TRANSCRIPTS API] Paused requests due to rate limit backoff ({interaction_id})")
            return {"status": "paused", "message": "Rate limited backoff active"}

        org_id, workspace_id, app_id, api_key, _, _, _ = cls._creds(sarvam_agent)

        if not (org_id and workspace_id and app_id and api_key):
            logger.warning("⚠️ Missing Sarvam Org/Workspace/App credentials for Analytics API.")
            return {"error": "Missing Sarvam Analytics API credentials in .env"}

        headers = {
            "X-API-Key": api_key
        }

        # 1. If interaction_id is not supplied, fetch recent interactions first
        if not interaction_id:
            from datetime import datetime, timedelta
            now = datetime.utcnow()
            start_dt = start_datetime or (now - timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
            end_dt = end_datetime or now.strftime("%Y-%m-%dT23:59:59Z")

            interactions_url = f"{SARVAM_API_BASE_URL}/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/interactions"
            try:
                res = requests.get(interactions_url, headers=headers, params={"start_datetime": start_dt, "end_datetime": end_dt}, timeout=10)
                if res.status_code in (429, 403):
                    _SARVAM_RATE_LIMITED_UNTIL = time.time() + 60
                    return {"status": "rate_limited", "message": "Rate limit / WAF block"}
                items = res.json().get("items", [])
                if items:
                    interaction_id = items[0].get("interaction_id")
                else:
                    return {"status": "empty", "message": "No interactions found in time window"}
            except Exception as e:
                logger.error(f"❌ [SARVAM ANALYTICS ERROR] List interactions failed: {e}")
                return {"error": str(e)}

        # 2. Fetch Transcript for the specific interaction_id
        transcript_url = f"{SARVAM_API_BASE_URL}/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/transcripts/{interaction_id}"
        try:
            transcript_res = requests.get(transcript_url, headers=headers, timeout=10)
            if transcript_res.status_code in (429, 403):
                _SARVAM_RATE_LIMITED_UNTIL = time.time() + 60
                logger.warning(f"⚠️ [SARVAM TRANSCRIPTS API]: Status {transcript_res.status_code} for {interaction_id} — Backing off API requests for 60s.")
                return {"status": "rate_limited", "message": "Rate limit / WAF block"}
            if not transcript_res.content:
                logger.warning(f"⚠️ [SARVAM TRANSCRIPTS API]: Empty body for {interaction_id}")
                return {"status": "empty", "message": "No transcript content returned"}
            try:
                return transcript_res.json()
            except Exception:
                logger.warning(f"⚠️ [SARVAM TRANSCRIPTS API]: Non-JSON response for {interaction_id}: {transcript_res.text[:200]}")
                return {"raw_text": transcript_res.text}
        except Exception as e:
            logger.error(f"❌ [SARVAM ANALYTICS ERROR] Fetch transcript failed: {e}")
            return {"error": str(e)}

    @classmethod
    def fetch_interaction_recording(cls, interaction_id: str, sarvam_agent=None):
        """
        Fetches interaction audio recording using Sarvam AI Analytics Recordings API.
        Accepts optional sarvam_agent for multi-agent credential switching.
        """
        global _SARVAM_RATE_LIMITED_UNTIL
        if time.time() < _SARVAM_RATE_LIMITED_UNTIL:
            logger.warning(f"⏳ [SARVAM RECORDINGS API] Paused requests due to rate limit backoff ({interaction_id})")
            return None

        org_id, workspace_id, app_id, api_key, _, _, _ = cls._creds(sarvam_agent)

        if not (org_id and workspace_id and app_id and api_key and interaction_id):
            return None

        headers = {"X-API-Key": api_key}
        url = f"{SARVAM_API_BASE_URL}/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/recordings/{interaction_id}"
        try:
            logger.info(f"🎙️ [SARVAM RECORDINGS API] Fetching audio recording for: {interaction_id}")

            # First attempt WITHOUT following redirects so we can capture the Location header
            res = requests.get(url, headers=headers, timeout=10, allow_redirects=False)

            if res.status_code in (429, 403):
                _SARVAM_RATE_LIMITED_UNTIL = time.time() + 60
                logger.warning(f"⚠️ [SARVAM RECORDINGS API]: Status {res.status_code} for {interaction_id} — Backing off API requests for 60s.")
                return None

            # Case 1: Redirect → Location header IS the audio file URL
            if res.status_code in (301, 302, 303, 307, 308):
                redirect_url = res.headers.get("Location")
                if redirect_url:
                    logger.info(f"✅ [SARVAM RECORDINGS API] Got redirect URL: {redirect_url}")
                    return redirect_url

            # Follow redirects for the actual content response
            if res.status_code in (301, 302, 303, 307, 308):
                res = requests.get(url, headers=headers, timeout=10, allow_redirects=True)

            if res.status_code == 200:
                content_type = res.headers.get("Content-Type", "")

                # Case 2: Empty body (no content)
                if not res.content:
                    logger.warning(f"⚠️ [SARVAM RECORDINGS API]: Empty body for {interaction_id}")
                    return None

                # Case 3: Audio/binary content returned directly → return the final URL
                if "audio" in content_type or "octet-stream" in content_type or "binary" in content_type:
                    final_url = res.url  # The URL after redirects
                    logger.info(f"✅ [SARVAM RECORDINGS API] Audio binary returned, final URL: {final_url}")
                    return final_url

                # Case 4: JSON response with a URL field
                try:
                    data = res.json()
                    print(f"✅ [SARVAM RECORDINGS API RESPONSE]: {data}")
                    if isinstance(data, dict):
                        audio_url = (
                            data.get("recording_url")
                            or data.get("audio_url")
                            or data.get("url")
                            or data.get("download_url")
                            or data.get("media_url")
                            or data.get("file_url")
                        )
                        return audio_url or data
                    return data
                except Exception:
                    # Response body exists but is not JSON — try to use the final URL
                    logger.warning(f"⚠️ [SARVAM RECORDINGS API]: Non-JSON body for {interaction_id}, using response URL")
                    return res.url if res.url != url else None
            else:
                logger.warning(f"⚠️ [SARVAM RECORDINGS API]: Status {res.status_code} for {interaction_id} — Body: {res.text[:200]}")
        except Exception as e:
            logger.error(f"❌ [SARVAM RECORDINGS API ERROR]: {e}")
        return None
