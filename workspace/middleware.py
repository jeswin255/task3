from django.http import Http404
from django.shortcuts import render
from django.utils.deprecation import MiddlewareMixin


class WorkspaceNotFoundMiddleware(MiddlewareMixin):
    def process_exception(self, request, exception):
        if isinstance(exception, Http404):
            return render(
                request,
                "workspace/error.html",
                {
                    "code": 404,
                    "message": "We couldn't find that page. It may have moved or you may not have access.",
                },
                status=404,
            )
        return None
