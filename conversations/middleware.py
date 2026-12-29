"""
Non-Intrusive 4xx / 5xx Error Audit Middleware
==============================================
Captures all 4xx and 5xx HTTP responses and unhandled exceptions into ServerErrorLog
without altering or interrupting any existing views, webhooks, or responses.
"""

import logging
import traceback

logger = logging.getLogger(__name__)


class ServerErrorAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request._audit_exception_tb = ""
        response = self.get_response(request)

        try:
            status_code = getattr(response, "status_code", 200)
            if status_code >= 400:
                path = (getattr(request, "path", "") or "")[:500]
                if path in ("/favicon.ico", "/robots.txt"):
                    return response

                series = "5xx" if status_code >= 500 else "4xx"
                method = (getattr(request, "method", "GET") or "GET")[:10]
                qs = (request.META.get("QUERY_STRING", "") or "")[:1000]

                user_display = "Anonymous"
                user = getattr(request, "user", None)
                if user is not None and getattr(user, "is_authenticated", False):
                    user_display = getattr(user, "username", "") or str(user)

                xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
                ip_addr = (xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR", ""))[:64]

                err_msg = ""
                try:
                    content = getattr(response, "content", b"")
                    if isinstance(content, (bytes, bytearray)) and content:
                        err_msg = content.decode("utf-8", errors="replace")[:1500]
                except Exception:
                    pass

                tb_text = getattr(request, "_audit_exception_tb", "") or ""

                from conversations.models import ServerErrorLog
                ServerErrorLog.objects.create(
                    series=series,
                    status_code=status_code,
                    method=method,
                    path=path,
                    query_string=qs,
                    user_display=user_display[:150],
                    ip_address=ip_addr,
                    error_message=err_msg,
                    traceback_text=tb_text[:8000],
                )
        except Exception as audit_err:
            logger.debug(f"[ServerErrorAuditMiddleware] Skipped logging due to: {audit_err}")

        return response

    def process_exception(self, request, exception):
        try:
            request._audit_exception_tb = traceback.format_exc()
        except Exception:
            pass
        return None
