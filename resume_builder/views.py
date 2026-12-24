from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from conversations.models import SarvamCallRecord
from resume_builder.models import GeneratedResume
from resume_builder.services.pipeline import get_active_resume_config, process_resume_for_call


def _user_can_access_call(user, call_record: SarvamCallRecord) -> bool:
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    if not profile:
        return False
    if call_record.sarvam_agent_id and profile.assigned_sarvam_agents.filter(id=call_record.sarvam_agent_id).exists():
        return True
    if call_record.created_by_id == user.id:
        return True
    if call_record.campaign and call_record.campaign.created_by_id == user.id:
        return True
    return False


@login_required
@xframe_options_sameorigin
def download_resume_pdf(request, call_record_id):
    """
    Downloads (or previews with ?inline=1) the generated Resume PDF for a SarvamCallRecord.
    """
    resume = get_object_or_404(
        GeneratedResume.objects.select_related("call_record", "call_record__sarvam_agent"),
        call_record_id=call_record_id,
    )
    if not _user_can_access_call(request.user, resume.call_record):
        return JsonResponse({"error": "Permission denied"}, status=403)

    if resume.status != "READY" or not resume.pdf_file:
        raise Http404("Resume PDF is not available for this call.")

    inline = request.GET.get("inline") in ("1", "true", "True")
    filename = resume.pdf_file.name.split("/")[-1]
    file_handle = resume.pdf_file.open("rb")
    response = FileResponse(file_handle, content_type="application/pdf")
    disposition = "inline" if inline else "attachment"
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    return response


@login_required
@require_POST
def regenerate_resume_pdf(request, call_record_id):
    """
    Manually triggers (or regenerates) Resume PDF extraction for a SarvamCallRecord.
    """
    call_record = get_object_or_404(
        SarvamCallRecord.objects.select_related("sarvam_agent"),
        id=call_record_id,
    )
    if not _user_can_access_call(request.user, call_record):
        return JsonResponse({"error": "Permission denied"}, status=403)

    if not get_active_resume_config(call_record):
        return JsonResponse({"error": "Resume builder is not enabled for this agent."}, status=400)

    process_resume_for_call(call_record, async_mode=False, force=True)
    resume = GeneratedResume.objects.filter(call_record=call_record).first()
    if resume and resume.status == "READY":
        return JsonResponse({
            "status": "READY",
            "download_url": f"/api/resume/download/{call_record.id}/",
            "candidate_name": resume.candidate_name,
        })
    return JsonResponse({
        "status": resume.status if resume else "FAILED",
        "error": resume.error_message if resume else "Could not generate resume.",
    }, status=422)
