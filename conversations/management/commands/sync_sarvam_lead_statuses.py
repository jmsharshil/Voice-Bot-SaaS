"""
Management command to normalize and synchronize SarvamCallRecord.status across
existing database records so that:
  - Row status badges
  - Top Stat Cards (Interested / High Intent, Callback, Not Interested)
  - Clicking Stat Card filters (case-sensitive PostgreSQL queries)
  - Kanban Board columns (Interested, Callback, Lost)
all stay 100% consistent.

Usage:
    python manage.py sync_sarvam_lead_statuses --dry-run
    python manage.py sync_sarvam_lead_statuses
"""

from django.core.management.base import BaseCommand
from conversations.models import SarvamCallRecord
from conversations.services.call_summarizer import (
    extract_sarvam_cdr_status,
    normalize_sarvam_explicit_status,
)

GENERIC_STATUSES = {
    "", "COMPLETED", "ANSWERED", "GENERAL_INQUIRY",
    "DIALING", "PENDING", "IN_PROGRESS", "QUEUED",
}


class Command(BaseCommand):
    help = "Normalizes and syncs SarvamCallRecord.status from Sarvam CDR / AI summary so cards & filters match 100%."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show how many records would be updated without writing to the database.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        qs = SarvamCallRecord.objects.all().only("id", "status", "summary")
        total = qs.count()
        updated = 0
        counts_by_transition = {}

        for rec in qs.iterator(chunk_size=500):
            raw_st = str(rec.status or "").strip()
            upper_st = raw_st.upper()
            summary = rec.summary if isinstance(rec.summary, dict) else {}

            target_st = None

            # 1. Explicit locked Sarvam CDR status
            if summary.get("status_source") == "sarvam_cdr":
                target_st = normalize_sarvam_explicit_status(summary.get("sarvam_status"))

            # 2. Explicit Sarvam status variable keys inside summary
            if not target_st and summary:
                det_st, _, _ = extract_sarvam_cdr_status(
                    summary,
                    keys=("lead_status", "user_status", "interest_status"),
                )
                if det_st:
                    target_st = det_st

            # 3. Normalize existing non-generic status string (e.g. 'interested' -> 'INTERESTED', 'Call Back Requested' -> 'CALLBACK')
            if not target_st and raw_st:
                norm_existing = normalize_sarvam_explicit_status(raw_st)
                if norm_existing:
                    target_st = norm_existing

            # 4. If DB status is still generic (e.g. COMPLETED), pull AI summary final_status if concrete
            if not target_st and upper_st in GENERIC_STATUSES and summary:
                target_st = normalize_sarvam_explicit_status(summary.get("final_status"))

            # 5. Ensure uppercase for any remaining non-empty status
            if not target_st and raw_st and raw_st != upper_st:
                target_st = upper_st

            if target_st and target_st != raw_st:
                key = f"{raw_st or '<empty>'} -> {target_st}"
                counts_by_transition[key] = counts_by_transition.get(key, 0) + 1
                updated += 1
                if not dry_run:
                    SarvamCallRecord.objects.filter(pk=rec.pk).update(status=target_st)

        mode_label = "[DRY RUN] " if dry_run else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode_label}Scanned {total} SarvamCallRecord(s); {'would update' if dry_run else 'updated'} {updated} record(s)."
            )
        )
        for transition, cnt in sorted(counts_by_transition.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  {transition}: {cnt}")
