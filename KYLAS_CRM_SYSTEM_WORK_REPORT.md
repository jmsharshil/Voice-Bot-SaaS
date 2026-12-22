# Kylas CRM Voice AI Calling & Sync System — Detailed Work Report

**Project:** Voice-Bot-SaaS (Kylas CRM ↔ Sarvam AI Voice Agent Integration)  
**Repository:** `Voice-Bot-SaaS` (`crm` branch)  
**Development Span:** October 6, 2026 – December 11, 2026  
**Report Generated:** December 21, 2026  

---

## 1. Executive Summary

This report documents the end-to-end engineering work completed to build, stabilize, and audit the automated **Kylas CRM Outbound Voice Calling & Post-Call CRM Synchronization System**.

The system automatically:
1. Receives real-time lead creation/update webhooks from **Kylas CRM**.
2. Validates, normalizes, and routes each lead to the appropriate city/center **Sarvam AI Voice Agent** (or applies strict whitelist rules).
3. Initiates outbound AI voice calls using per-agent credentials and optional pinned commit versions.
4. Captures post-call **CDR** data (duration, IST timestamps, transcript, AI summary, audio recording, and lead temperature).
5. Pushes call activity logs and updates the **Lead Temperature** (`Hot` / `Warm` / `Cold`) back into **Kylas CRM**.
6. Logs **100% of incoming webhooks** in a dedicated audit trail (`KylasWebhookLeadAudit`) with CSV proof export and lead reconciliation APIs.

---

## 2. End-to-End Architecture

```mermaid
flowchart TD
    A["Kylas CRM Lead Webhook (POST /api/webhook/trigger-call/)"] --> B["Immediate Audit Log (KylasWebhookLeadAudit: RECEIVED)"]
    B --> C["Extract Lead Fields & Normalize Phone (E.164)"]
    C --> D{"City / Campaign Router (KylasCityAgentMapping + KylasWebhookConfig)"}
    D -->|"Not Allowed / Inactive City"| E["Mark Audit SKIPPED (Return HTTP 200)"]
    D -->|"Allowed + Agent Matched"| F["Check Active Pinned Version (SarvamAgentVersionMapping)"]
    F --> G["Trigger Sarvam Outbound Call (with 422 Fallback & 429/5xx Retry)"]
    G -->|"Success"| H["Audit TRIGGERED / DIALING + Record ID Embedded in Callback URL"]
    G -->|"API Error (e.g. 402)"| I["Audit FAILED (Return HTTP 200 so Kylas stays active)"]
    H --> J["Sarvam CDR Webhook (/api/webhook/sarvam/cdr/)"]
    J --> K["Match CallRecord via record_id / Active Status Priority"]
    K --> L["Convert IST -> UTC & Map Duration > 0 to 'connected'"]
    L --> M["POST /v1/call-logs/ to Kylas CRM"]
    M --> N["PATCH / PUT /v1/leads/{id}/ (Hot=1444375, Warm=1444376, Cold=1444377)"]
    N --> O["Update Audit with CONNECTED / NO_ANSWER & Kylas Sync Proof"]
```

---

## 3. Detailed Work Breakdown by Module

### 3.1 Incoming Webhook Parsing, Phone Normalization & Health Protection
* **Files:** `conversations/incoming_webhooks.py`, `conversations/services/kylas_sarvam_bridge.py`
* **Key Components Implemented:**
  * **Nested Kylas Payload Parser (`_extract_lead_fields`):** Parses nested Kylas JSON (`entity.id`, `entity.firstName`, `entity.lastName`, `entity.phoneNumbers`, `entity.city`, `entity.campaign.value`, `entity.utmCampaign`, `entity.utmSource`, `entity.customFieldValues`) as well as flat webhook payloads.
  * **Multi-Entry Phone Fallback:** Sorts `phoneNumbers` with `primary: true` first and falls back to secondary phone entries if the primary entry is empty or invalid.
  * **E.164 Phone Normalization (`normalize_phone_e164`):** Cleans spaces, hyphens, parentheses, leading `0`s (`098765-43210` → `+919876543210`), `00` prefixes, and duplicated `+91`/`91` prefixes while protecting valid 10-digit Indian numbers starting with `91` (e.g., `9104142402` → `+919104142402`).
  * **Kylas Webhook Auto-Deactivation Prevention:** Configured `incoming_trigger_webhook` to always return `HTTP 200` on valid payload receipt—even when Sarvam AI returns an error (such as `402 Insufficient Balance`) or a lead is blocked/skipped—so Kylas CRM's automated health monitor never disables the webhook.

---

### 3.2 Dynamic City/Campaign-to-Agent Routing & Calling Control
* **Files:** `conversations/services/kylas_city_router.py`, `conversations/models.py`, `conversations/admin.py`
* **Migrations:** `0025_kylascityagentmapping.py`, `0026_kylaswebhookconfig.py`, `0027_alter_kylaswebhookconfig_calling_mode.py`
* **Key Components Implemented:**
  * **Campaign-First Center Extraction (`extract_target_center`):** Prioritizes `entity.campaign.value` exclusively when present (preventing accidental fallback to `entity.city` when the campaign specifies the target center), followed by `utmCampaign`/`utmSource`/`utmMedium`, `entity.city`, and `customFieldValues`.
  * **Indian City Alias Matching (`CITY_ALIASES`):** Handles common spelling variations (`Bengaluru`/`Bangalore`, `Amdavad`/`Ahmedabad`, `Baroda`/`Vadodara`, `Bombay`/`Mumbai`, `Calcutta`/`Kolkata`, `Poona`/`Pune`, `Gurgaon`/`Gurugram`, `Cochin`/`Kochi`, `Mysore`/`Mysuru`, `Trivandrum`/`Thiruvananthapuram`).
  * **Database Mapping (`KylasCityAgentMapping`):** Allows admins to add, edit, and toggle city-to-agent assignments in Django Admin with zero code changes.
  * **Master Calling Control (`KylasWebhookConfig`):** Singleton admin configuration supporting:
    * `is_enabled`: Master pause/resume switch.
    * `calling_mode`: `MAPPED_ONLY` (strict city whitelist) vs. `ALL_CITIES` (with `default_fallback_agent`).
    * `log_skipped_calls`: Optional `SarvamCallRecord` logging for skipped leads.

---

### 3.3 Sarvam Outbound Calling, Self-Healing Fallbacks & Version Pinning
* **Files:** `conversations/services/kylas_sarvam_bridge.py`, `conversations/models.py`, `conversations/admin.py`
* **Migration:** `0030_sarvamagentversionmapping.py`
* **Key Components Implemented:**
  * **Per-Agent Credential Isolation (`SarvamAgentService._creds`):** Switches `org_id`, `workspace_id`, `app_id`, `api_key`, `connection_id`, `agent_phone`, and `webhook_domain` dynamically per routed `SarvamAgent`.
  * **422 Variable Self-Healing:** If Sarvam rejects undeclared `agent_variables` with HTTP 422, parses the rejected field names from the error response and retries with only accepted variables, then `user_name` only, then `{}`.
  * **Transient Retry (`_post_with_transient_retry`):** Automatically retries up to 3 attempts on transient HTTP `429`, `500`, `502`, `503`, `504`, or network/timeout errors while failing fast on permanent errors (`402`, `401`, `403`).
  * **Per-Agent Commit / Version Mapping (`SarvamAgentVersionMapping`):** Allows pinning a specific numeric Sarvam commit version (`app_version: <int>`, e.g. `3`, `5`, `28`) per agent in Django Admin; unmapped or inactive agents automatically fall back to `version_filter: "latest"`.

---

### 3.4 Post-Call CDR Matching & Kylas CRM Activity Sync
* **Files:** `conversations/views.py`, `conversations/services/kylas_sarvam_bridge.py`
* **Key Components Implemented:**
  * **Direct CDR-to-Record Correlation:** Embeds `record_id` in Sarvam's CDR callback URL (`?call_type=outbound&record_id=<id>`) and prioritizes active `DIALING`/`PENDING`/`IN_PROGRESS`/`QUEUED` records when matching by phone/name, eliminating mismatches on shared agent phone numbers.
  * **Comprehensive Duration Extraction:** Reads `call_duration_seconds`, `duration_in_seconds`, `duration`, `call_duration`, `call_length`, timestamp differences, and transcript turns so answered calls are never misclassified as `0s`.
  * **Answered Call Outcome Mapping:** Any call with `duration > 0` is mapped to `"connected"` in Kylas CRM with its exact duration; `0s` calls map to `"no_answer"`, `"busy"`, or `"rejected"` (avoiding `"missed"`, which causes Kylas HTTP 500 on outgoing calls).
  * **IST-to-UTC Timestamp Conversion (`format_to_kylas_utc_iso`):** Converts Sarvam's IST timestamps to true UTC (`YYYY-MM-DDTHH:MM:SS.000Z`) so Kylas CRM's `Asia/Calcutta` (+05:30) display shows the exact Indian Standard Time.
  * **Rich Notes & Safe Recording Attachment:** Sends AI summary + structured qualification tags (`Outcome`, `Temperature`, `Stage`, `Sentiment`, `Interest`) and attaches `callRecording` only when a valid `http`/`https` URL exists.
  * **Diagnostic Error Hints:** Logs clear explanations for Kylas HTTP 422 codes (`02003002` = Lead missing/deleted/wrong tenant; `02003003` = Phone mismatch on lead).

---

### 3.5 Automatic Kylas Lead Temperature Synchronization
* **Files:** `conversations/services/kylas_sarvam_bridge.py`, `conversations/views.py`
* **Key Components Implemented:**
  * **Picklist Mapping (`KYLAS_TEMP_MAP`):** Maps CDR `lead_temperature` values to Kylas's `companyEmployees` picklist IDs:
    * `Hot` → `1444375`
    * `Warm` → `1444376`
    * `Cold` → `1444377`
  * **Conflict-Free Update (`KylasService.update_lead_temperature`):**
    * Primary: Surgical RFC 6902 `PATCH` (`application/json-patch+json`) on `/companyEmployees` to avoid overwriting workflow-controlled fields.
    * Fallback: Clean `GET` + `PUT` after stripping read-only/system fields (`id`, `createdAt`, `updatedAt`, `metaData`, `actualClosureDate`, `taskDueOn`, `meetingScheduledOn`, `convertedAt`, nulls, etc.).
    * Workflow Lock Retry: Automatically waits `1.5s` and retries if Kylas returns `HTTP 400 (000000)` / `409` / `5xx` immediately after a Call Log triggers a Kylas workflow.

---

### 3.6 End-to-End Webhook Lead Audit, Proof Export & Reconciliation
* **Files:** `conversations/models.py`, `conversations/admin.py`, `conversations/incoming_webhooks.py`, `conversations/urls.py`
* **Migration:** `0029_kylaswebhookleadaudit.py`
* **Key Components Implemented:**
  * **Audit Model (`KylasWebhookLeadAudit`):** Captures every incoming webhook before any routing/filtering and updates across 4 stages:
    1. Webhook Receipt (`received_at`, `crm_lead_id`, `raw_phone`, `normalized_phone`, `detected_city`, `routed_agent`, `raw_payload`)
    2. Trigger Proof (`TRIGGERED`, `SKIPPED`, `BLOCKED`, `FAILED`, `sarvam_attempt_id`, `sarvam_http_status`, `trigger_reason`)
    3. CDR Outcome (`CONNECTED`, `NO_ANSWER`, `BUSY`, `REJECTED`, `DIALING`, `FAILED`, `NOT_TRIGGERED`, duration, summary, recording URL)
    4. Kylas Sync (`SUCCESS`, `ERROR`, `SKIPPED`, `NOT_APPLICABLE`, `kylas_call_log_id`, `kylas_temp_sync_status`)
  * **Django Admin (`KylasWebhookLeadAuditAdmin`):** Searchable/filterable UI with 1-click actions:
    * `Export Selected as Client Proof CSV` (27-column report)
    * `Retry Triggering Selected FAILED / BLOCKED Calls`
    * `Re-Push Selected CDRs to Kylas CRM`
  * **Staff/Admin REST APIs:**
    * `GET /api/kylas/webhook-audit/` — Filtered JSON summary & lead-level records
    * `GET /api/kylas/webhook-audit/export/` — Full CSV proof download
    * `POST /api/kylas/webhook-audit/reconcile/` — Bulk dispute verification by `lead_ids` and `phones` across both `KylasWebhookLeadAudit` and historical `SarvamCallRecord` entries

---

## 4. Work Done on the Kylas CRM Platform & CRM-Side Coordination

In addition to our Django/Sarvam backend, the following configuration, integration, and verification work was carried out directly with the **Kylas CRM Platform** (`tenantId: 11176`, API User `35860` / `iiiEM HO`):

1. **Outbound Lead Webhook Configuration (`webhookId: 6848`):**
   * Configured Kylas CRM's `LEAD_CREATED` webhook to push real-time lead JSON payloads (including Facebook Lead Integration, Website, and Manual Web leads) to our voice-bot endpoint (`/api/webhook/trigger-call/agent/<id>/`).
   * Monitored webhook delivery health and re-activated/verified webhook status after resolving `HTTP 400` auto-pause triggers.
2. **Kylas REST API Authentication & Permissions:**
   * Integrated Kylas `Universal API Key` (`api-key` header) for automated read/write access to `/v1/call-logs/` and `/v1/leads/{id}/`.
3. **Kylas Call Logs Integration (`POST /v1/call-logs/`):**
   * Verified and aligned our payload with Kylas CRM's strict schema rules:
     * `callType: "outgoing"` with valid `outcome` values (`connected`, `no_answer`, `busy`, `rejected`).
     * `relatedTo` mapping (`id`, `entity: "lead"`, and matching `phoneNumber`).
     * `startTime` in UTC (`Z`) aligned with Kylas's `Asia/Calcutta` (`+05:30`) account timezone so Indian Standard Time displays accurately on the Kylas dashboard.
     * `notes` array for AI Summary + `Outcome | Temperature | Stage | Sentiment | Interest`, plus valid `callRecording` URL attachment.
4. **Lead Temperature Picklist Mapping (`companyEmployees`):**
   * Coordinated with the Kylas CRM team to identify the internal field name (`companyEmployees`) and extract/verify the exact picklist option IDs in Kylas (`1444375` = Hot, `1444376` = Warm, `1444377` = Cold).
   * Tested and verified live `PATCH` (`application/json-patch+json`) and `PUT` lead updates against Kylas Lead records so the Lead Temperature dropdown updates automatically after calls.
5. **Kylas Workflow Conflict Handling (`"Pipeline Stage Move Assigned( AI Call)"` / `WF_24479`):**
   * Diagnosed live concurrency conflicts where Kylas's internal workflow updated lead stage and `cfTotalNumberOfCalls` immediately after Call Log creation, and engineered surgical `PATCH` + retry logic so both Kylas's workflow and our Lead Temperature update succeed together cleanly.

---

## 5. Major Production Issues Diagnosed & Fixed

| Date | Issue Reported | Root Cause Found | Permanent Fix Applied |
| :--- | :--- | :--- | :--- |
| **Oct 23 – Oct 31, 2026** | Initial Kylas integration & multi-agent support | Single-agent static config; nested Kylas payload parsing needed | Built `KylasService`, `SarvamAgentService._creds`, and nested Kylas parser |
| **Nov 3, 2026** | `HTTP 500` on Kylas Call Log push | Kylas rejects `"outcome": "missed"` for outgoing calls and empty `callRecording` strings | Mapped unanswered outgoing calls to `"no_answer"` and omitted empty `callRecording` |
| **Nov 3, 2026** | Answered calls (e.g. 77s) showing as "No Answer" in Kylas | `log_call_activity` only checked `call_duration_seconds` at root and defaulted to `0` | Passed `rec.duration_seconds` + multi-field/timestamp fallback; `duration > 0` always maps to `"connected"` |
| **Nov 3, 2026** | Wrong city agent selected when `entity.city` differed from `campaign.value` | City router fell back to `entity.city` | Made `campaign.value` primary/exclusive when present |
| **Nov 5, 2026** | Third-party Kylas push skipped on shared-number agents | CDR matcher latched onto older completed Inbound `SarvamCallRecord` on same phone | Embedded `record_id` in CDR callback URL and prioritized active `DIALING`/`PENDING` records |
| **Nov 5, 2026** | Kylas `HTTP 422` (`02003002` / `02003003`) | Deleted/missing test leads (`02003002`) or phone mismatch (`02003003`) | Added explicit diagnostic hints in logs and audit records |
| **Nov 19, 2026** | Call time displayed +5.5 hours ahead on Kylas dashboard | IST timestamps had `.000Z` appended, causing Kylas to add +05:30 again | Added `format_to_kylas_utc_iso` to convert IST → true UTC before sending |
| **Nov 24, 2026** | Kylas webhook auto-deactivated on `402 Insufficient Balance` | Webhook endpoint returned `HTTP 400`, triggering Kylas auto-disable | Changed webhook responses to `HTTP 200` with structured error JSON |
| **Nov 26 – Dec 1, 2026** | `HTTP 400 (000000)` on Lead Temperature update & note/dropdown mismatch | Concurrent Kylas workflow lock after Call Log + full `PUT` sending read-only fields | Added surgical `PATCH` (`application/json-patch+json`), clean `PUT` fallback, `1.5s` retry, and single-source temperature sync |
| **Dec 1, 2026** | Client dispute over whether every webhook lead was dialed | No unified audit table for blocked/failed/skipped leads; phone formatting & `call_duration_seconds` gaps | Built `KylasWebhookLeadAudit`, CSV export, reconcile API, `normalize_phone_e164`, transient retry, and duration fix |
| **Dec 11, 2026** | Client requested pinned Sarvam commit version per agent | All calls hardcoded `"version_filter": "latest"` | Built `SarvamAgentVersionMapping` in Django Admin with `app_version` pinning & `latest` fallback |

---

## 6. Git Commit History (Kylas System Milestones)

* `f2a0095` (`2026-10-06`) — `royal_enfiled and kylas devlopment`
* `489f385` (`2026-10-23`) — `kylas api solved`
* `fa0c0d2` (`2026-10-31`) — `kylas multiple voice agent devlopment`
* `19a5482` (`2026-11-03`) — `kylas 500 error solved`
* `a460d04` (`2026-11-03`) — `kylas call mapping solved`
* `df0f955` (`2026-11-05`) — `agent kylas third party skip`
* `bbaa973` (`2026-11-19`) — `kylas timing issue solved`
* `6c652ba` (`2026-11-24`) — `icemake dashboard and kylas healthy webhook`
* `49457ab` (`2026-11-26`) — `kylas lead temprature and icemake live eng number`
* `60181d5` (`2026-11-27`) — `kylas lead temp added`
* `f5357ca` (`2026-12-01`) — `kylas audit log`
* `c55ce77` (`2026-12-01`) — `kylas error solved`
* `fef032b` (`2026-12-11`) — `app version commit system added for sarvam agent`

---

## 7. Estimated Engineering Hours Breakdown

> **Note:** Exact time-tracking logs are not stored in the repository; the table below provides a realistic **engineering effort estimate** based on the 13 Kylas commits, 6 database migrations, live API debugging/testing, and production fixes across **Oct 6 – Dec 11, 2026**.

| Workstream / Module | Scope Covered | Estimated Hours |
| :--- | :--- | :---: |
| **1. Core Kylas ↔ Sarvam Bridge & Webhook Ingestion** | Nested payload parser, `KylasService`, `SarvamAgentService`, multi-agent creds, 422 variable self-healing | **10 – 12 hrs** |
| **2. Dynamic City/Campaign Router & Admin Controls** | `KylasCityAgentMapping`, `KylasWebhookConfig`, strict `campaign.value` routing, city aliases, 3 migrations | **6 – 8 hrs** |
| **3. CDR Sync, Outcome Mapping & Timezone Fixes** | `record_id` correlation, active-record priority, HTTP 500 fix, answered duration mapping, IST→UTC conversion | **8 – 10 hrs** |
| **4. Lead Temperature Picklist Sync & Workflow Lock Fix** | Live Kylas API discovery (`1444375`/`76`/`77`), `PATCH` + clean `PUT` fallback, `400 (000000)` retry | **6 – 8 hrs** |
| **5. Webhook Audit System, Phone Normalization & Reconcile APIs** | `KylasWebhookLeadAudit` model/migration, `normalize_phone_e164`, transient retry, Admin actions, CSV export, reconcile API, E2E test suite | **10 – 12 hrs** |
| **6. Per-Agent Sarvam Version Pinning** | `SarvamAgentVersionMapping` model, migration, Admin inline controls, `app_version` trigger logic & verification | **3 – 4 hrs** |
| **7. Live Server Log Diagnostics, API Verification & Deployment Support** | Investigating live production logs (`402`, `422`, `400`, `500`, timezone, skipped pushes) and verifying live Kylas responses | **5 – 6 hrs** |
| **Total Estimated Engineering Effort** | **End-to-End Kylas Calling & Sync System** | **~48 – 60 hrs** |

---

## 8. Additional Supporting Components, Security & Deployment Checklist

1. **Background Recording Retry (`_retry_fetch_recording` in `conversations/views.py`):**
   * Because Sarvam AI takes 30–90 seconds after a call ends to finalize audio files, a background thread automatically retries fetching the recording up to **4 times (every 60s)** using the routed agent's credentials and updates both `SarvamCallRecord.audio_url` and `KylasWebhookLeadAudit.recording_url`.
2. **Post-Call AI Summary & Tagging (`process_and_save_call_record_summary`):**
   * Runs asynchronously after CDR ingestion whenever a transcript or `duration > 0` is present to populate lead status, tags, sentiment, and summary.
3. **Agent Quota Protection (`SarvamAgent.is_minutes_exhausted`):**
   * Checks remaining call minutes before dialing; if exhausted, blocks the call cleanly, logs `BLOCKED` in `KylasWebhookLeadAudit`, and still returns `HTTP 200` to Kylas so the webhook stays active.
4. **Access Control & Security:**
   * All audit, CSV export, and dispute-reconciliation APIs (`/api/kylas/webhook-audit/`, `/export/`, `/reconcile/`) enforce authenticated **Staff / Superuser** access (`_check_audit_access`).
   * All Kylas credentials (`KYLAS_API_KEY`, `KYLAS_API_BASE_URL`) are stored in `.env`, and Sarvam agent credentials are isolated per `SarvamAgent` in the database.
5. **Production Deployment Checklist:**
   * Run database migrations for `conversations` (`0025` through `0030`):
     ```bash
     python manage.py migrate conversations
     ```
   * Verify `.env` contains `KYLAS_API_KEY`, `KYLAS_API_BASE_URL`, and `MY_PUBLIC_DOMAIN`.
   * Configure **Kylas City Agent Mappings**, **Kylas Webhook Calling Control**, and **Sarvam Agent Version Mappings** in Django Admin.

