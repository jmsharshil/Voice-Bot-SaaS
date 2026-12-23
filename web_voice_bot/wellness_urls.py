from django.urls import re_path
from . import wellness_views

urlpatterns = [
    re_path(r"^members/register/?$", wellness_views.register_member, name="wellness-member-register"),
    re_path(r"^members/?$", wellness_views.list_members, name="wellness-member-list"),
    re_path(r"^members/(?P<member_id>[^/]+)/?$", wellness_views.get_member_detail, name="wellness-member-detail"),
    re_path(r"^checkins/?$", wellness_views.checkins_view, name="wellness-checkins"),
    re_path(r"^admin/summary/?$", wellness_views.admin_summary, name="wellness-admin-summary"),
]
