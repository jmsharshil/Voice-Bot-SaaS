from django.urls import path
from .views import download_resume_pdf, regenerate_resume_pdf

urlpatterns = [
    path("download/<int:call_record_id>/", download_resume_pdf, name="resume-download"),
    path("regenerate/<int:call_record_id>/", regenerate_resume_pdf, name="resume-regenerate"),
]
