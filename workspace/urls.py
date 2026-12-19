from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("accounts/login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/register/", views.register, name="register"),
    path("accounts/profile/", views.profile, name="profile"),
    path("workspace/", views.dashboard, name="dashboard"),
    path("projects/new/", views.project_create, name="project_create"),
    path("projects/<int:project_id>/", views.project_board, name="project_board"),
    path("projects/<int:project_id>/team/", views.project_team, name="project_team"),
    path("projects/<int:project_id>/members/<int:user_id>/remove/", views.member_remove, name="member_remove"),
    path("projects/<int:project_id>/tasks/new/", views.task_create, name="task_create"),
    path("projects/<int:project_id>/tasks/<int:task_id>/", views.task_detail, name="task_detail"),
    path("projects/<int:project_id>/tasks/<int:task_id>/edit/", views.task_edit, name="task_edit"),
    path("projects/<int:project_id>/tasks/<int:task_id>/status/", views.task_status_update, name="task_status_update"),
    path("projects/<int:project_id>/tasks/<int:task_id>/delete/", views.task_delete, name="task_delete"),
    path("projects/<int:project_id>/tasks/<int:task_id>/comments/", views.comment_create, name="comment_create"),
    path(
        "projects/<int:project_id>/tasks/<int:task_id>/comments/<int:comment_id>/edit/",
        views.comment_edit,
        name="comment_edit",
    ),
    path(
        "projects/<int:project_id>/tasks/<int:task_id>/comments/<int:comment_id>/delete/",
        views.comment_delete,
        name="comment_delete",
    ),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/<int:notification_id>/", views.notification_open, name="notification_open"),
    path("notifications/read-all/", views.notifications_read_all, name="notifications_read_all"),
    path("<path:unmatched_path>", views.page_not_found, name="not_found"),
]
