from django.urls import re_path
from .consumers import WebVoiceConsumer

websocket_urlpatterns = [
    re_path(r"^ws/web-voice/(?P<session_id>[^/]+)/$", WebVoiceConsumer.as_asgi()),
]
