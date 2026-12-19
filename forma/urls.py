from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="dashboard", permanent=False)),
    path("", include("workspace.urls")),
]

handler403 = "workspace.views.permission_denied"
handler404 = "workspace.views.page_not_found"
