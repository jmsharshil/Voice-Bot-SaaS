import re
import time
from datetime import datetime

from django.db import transaction
from django.db.models import F, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication

from .models import WellnessCheckIn, WellnessMember


def _iso_utc(dt) -> str:
    if not dt:
        return ""
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _generate_member_id() -> str:
    year = timezone.localdate().year
    prefix = f"AIA-{year}-"
    existing_ids = WellnessMember.objects.filter(id__startswith=prefix).values_list("id", flat=True)
    max_seq = 1000
    for mid in existing_ids:
        tail = mid[len(prefix):]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"{prefix}{max_seq + 1}"


def _generate_checkin_id() -> str:
    base_ms = int(time.time() * 1000)
    candidate = f"CHK-{base_ms}"
    offset = 1
    while WellnessCheckIn.objects.filter(id=candidate).exists():
        candidate = f"CHK-{base_ms + offset}"
        offset += 1
    return candidate


def _normalize_digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def _find_member_by_phone_or_name(phone: str, name: str):
    member = WellnessMember.objects.filter(phone=phone).first()
    if member:
        return member
    target_digits = _normalize_digits(phone)
    if target_digits:
        for cand in WellnessMember.objects.all():
            if _normalize_digits(cand.phone) == target_digits:
                return cand
    if name:
        return WellnessMember.objects.filter(name__iexact=name).first()
    return None


def _serialize_member(member: WellnessMember, checked_in_status: str | None = None) -> dict:
    data = {
        "id": member.id,
        "name": member.name,
        "phone": member.phone,
        "registeredAt": _iso_utc(member.registered_at),
    }
    if checked_in_status is not None:
        data["status"] = checked_in_status
    return data


def _serialize_checkin(record: WellnessCheckIn) -> dict:
    return {
        "id": record.id,
        "memberId": record.member_id_code or (record.member.id if record.member else ""),
        "memberName": record.member_name,
        "phone": record.phone,
        "timestamp": _iso_utc(record.timestamp),
        "dateKey": record.date_key.isoformat(),
        "method": record.method,
        "status": "Checked In",
    }


@csrf_exempt
@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def register_member(request):
    """POST /api/members/register"""
    body = request.data if isinstance(request.data, dict) else {}
    name = str(body.get("name") or "").strip()
    phone = str(body.get("phone") or "").strip()

    if not name or not phone:
        return Response(
            {"error": "Both name and phone are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    today = timezone.localdate()
    method = str(body.get("method") or "manual").strip() or "manual"
    if method not in ("qr_scan", "manual"):
        method = "manual"

    with transaction.atomic():
        member = WellnessMember.objects.create(
            id=_generate_member_id(),
            name=name,
            phone=phone,
        )
        if not WellnessCheckIn.objects.filter(phone=phone, date_key=today).exists():
            WellnessCheckIn.objects.create(
                id=_generate_checkin_id(),
                member=member,
                member_id_code=member.id,
                member_name=member.name,
                phone=member.phone,
                date_key=today,
                method=method,
            )

    return Response(
        {
            "status": "Registered",
            "member": _serialize_member(member),
        },
        status=status.HTTP_201_CREATED,
    )


@csrf_exempt
@api_view(["GET"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def list_members(request):
    """GET /api/members"""
    search = str(request.query_params.get("search") or "").strip()
    qs = WellnessMember.objects.all()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(phone__icontains=search) | Q(id__icontains=search))

    today = timezone.localdate()
    today_phones = set(WellnessCheckIn.objects.filter(date_key=today).values_list("phone", flat=True))
    today_member_ids = set(
        WellnessCheckIn.objects.filter(date_key=today).values_list("member_id_code", flat=True)
    )

    members = []
    for m in qs:
        is_checked_in = (m.phone in today_phones) or (m.id in today_member_ids)
        members.append(_serialize_member(m, checked_in_status="Checked In" if is_checked_in else "Registered"))

    return Response({"members": members}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["GET"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def get_member_detail(request, member_id: str):
    """GET /api/members/:id"""
    member = WellnessMember.objects.filter(id=member_id).first()
    if not member:
        return Response({"error": "Member ID not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response({"member": _serialize_member(member)}, status=status.HTTP_200_OK)


@csrf_exempt
@api_view(["GET", "POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def checkins_view(request):
    """GET /api/checkins and POST /api/checkins"""
    if request.method == "POST":
        body = request.data if isinstance(request.data, dict) else {}
        name = str(body.get("name") or "").strip()
        phone = str(body.get("phone") or "").strip()
        method = str(body.get("method") or "manual").strip() or "manual"
        if method not in ("qr_scan", "manual"):
            method = "manual"

        if not name or not phone:
            return Response(
                {"error": "Both name and phone are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        today = timezone.localdate()
        existing = WellnessCheckIn.objects.filter(phone=phone, date_key=today).first()
        if existing:
            return Response(
                {
                    "alreadyCheckedInToday": True,
                    "status": "Checked In",
                    "record": _serialize_checkin(existing),
                },
                status=status.HTTP_200_OK,
            )

        member = _find_member_by_phone_or_name(phone, name)
        record = WellnessCheckIn.objects.create(
            id=_generate_checkin_id(),
            member=member,
            member_id_code=member.id if member else "WALKIN",
            member_name=name,
            phone=phone,
            date_key=today,
            method=method,
        )

        return Response(
            {
                "alreadyCheckedInToday": False,
                "status": "Checked In",
                "record": _serialize_checkin(record),
            },
            status=status.HTTP_201_CREATED,
        )

    # GET /api/checkins
    date_param = str(request.query_params.get("date") or "").strip()
    search = str(request.query_params.get("search") or "").strip()

    qs = WellnessCheckIn.objects.select_related("member").all()
    if date_param:
        try:
            parsed_date = datetime.strptime(date_param, "%Y-%m-%d").date()
            qs = qs.filter(date_key=parsed_date)
        except ValueError:
            return Response({"error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

    if search:
        qs = qs.filter(
            Q(member_name__icontains=search)
            | Q(phone__icontains=search)
            | Q(member_id_code__icontains=search)
        )

    return Response(
        {"checkIns": [_serialize_checkin(rec) for rec in qs]},
        status=status.HTTP_200_OK,
    )


@csrf_exempt
@api_view(["GET"])
@authentication_classes([JWTAuthentication])
@permission_classes([AllowAny])
def admin_summary(request):
    """
    GET /api/admin/summary
    - Without ?date=: returns all-time totalRegistrations, totalCheckIns (non-registration check-ins),
      and totalPresentToday = totalRegistrations + totalCheckIns.
    - With ?date=YYYY-MM-DD: returns that particular date's registrations, check-ins,
      and totalPresentToday = totalRegistrations + totalCheckIns.
    """
    date_param = str(request.query_params.get("date") or "").strip()
    tz = timezone.get_current_timezone()

    non_reg_checkins = WellnessCheckIn.objects.annotate(
        reg_date=TruncDate("member__registered_at", tzinfo=tz)
    ).filter(Q(member__isnull=True) | ~Q(date_key=F("reg_date")))

    if date_param:
        try:
            target_date = datetime.strptime(date_param, "%Y-%m-%d").date()
        except ValueError:
            return Response({"error": "Invalid date format. Use YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        reg_count = WellnessMember.objects.annotate(
            reg_date=TruncDate("registered_at", tzinfo=tz)
        ).filter(reg_date=target_date).count()
        checkin_count = non_reg_checkins.filter(date_key=target_date).count()
        date_label = target_date.isoformat()
    else:
        reg_count = WellnessMember.objects.count()
        checkin_count = non_reg_checkins.count()
        date_label = "all"

    return Response(
        {
            "date": date_label,
            "totalPresentToday": reg_count + checkin_count,
            "totalRegistrations": reg_count,
            "totalCheckIns": checkin_count,
        },
        status=status.HTTP_200_OK,
    )
