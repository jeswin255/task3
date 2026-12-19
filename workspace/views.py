from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods

from .forms import CommentForm, InviteForm, ProfileForm, ProjectForm, RegistrationForm, TaskForm
from .models import (
    Notification,
    Project,
    ProjectActivity,
    ProjectMembership,
    Task,
)


def _member_project(user, project_id):
    return get_object_or_404(Project.objects.filter(memberships__user=user), pk=project_id)


def _activity(project, actor, message, task=None):
    ProjectActivity.objects.create(project=project, actor=actor, task=task, message=message)
    project.save(update_fields=["updated_at"])


def _notify(user, actor, project, kind, message, task=None):
    if user and user != actor:
        Notification.objects.create(
            recipient=user, actor=actor, project=project, task=task, kind=kind, message=message
        )


def _can_manage_task(user, task):
    return task.creator_id == user.id or task.project.owner_id == user.id


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
        login(request, user)
        messages.success(request, "Your FORMA workspace is ready.")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


@login_required
def dashboard(request):
    projects = Project.objects.filter(memberships__user=request.user).distinct().prefetch_related("memberships", "tasks")
    project_ids = projects.values_list("id", flat=True)
    today = timezone.localdate()
    attention = Task.objects.filter(project_id__in=project_ids).filter(
        Q(assignee=request.user) | Q(creator=request.user)
    ).exclude(status=Task.DONE).select_related("project", "assignee")
    overdue_tasks = attention.filter(due_date__lt=today)[:5]
    upcoming_tasks = attention.filter(due_date__gte=today, due_date__lte=today + timedelta(days=7)).order_by(
        "due_date"
    )[:6]
    assigned_tasks = Task.objects.filter(
        project_id__in=project_ids, assignee=request.user
    ).exclude(status=Task.DONE).select_related("project").order_by("due_date", "-updated_at")[:6]
    activities = ProjectActivity.objects.filter(project_id__in=project_ids).select_related(
        "project", "actor", "task"
    )[:8]
    return render(
        request,
        "workspace/dashboard.html",
        {
            "projects": projects,
            "overdue_tasks": overdue_tasks,
            "upcoming_tasks": upcoming_tasks,
            "assigned_tasks": assigned_tasks,
            "activities": activities,
        },
    )


def _forbidden(request, message="You do not have permission to access this page."):
    return render(request, "workspace/error.html", {"code": 403, "message": message}, status=403)


def permission_denied(request, exception=None):
    return _forbidden(request)


def page_not_found(request, exception=None, unmatched_path=None):
    return render(
        request,
        "workspace/error.html",
        {"code": 404, "message": "We couldn't find that page. It may have moved or you may not have access."},
        status=404,
    )


@login_required
@require_http_methods(["GET", "POST"])
def project_create(request):
    form = ProjectForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            ProjectMembership.objects.create(project=project, user=request.user, role=ProjectMembership.OWNER)
            _activity(project, request.user, "created the project")
        messages.success(request, "Project created. Invite your team when you're ready.")
        return redirect("project_board", project_id=project.pk)
    return render(request, "workspace/project_form.html", {"form": form, "heading": "Create a project"})


@login_required
def project_board(request, project_id):
    project = _member_project(request.user, project_id)
    tasks = project.tasks.select_related("assignee", "creator").prefetch_related("comments")
    search = request.GET.get("q", "").strip()
    assignee = request.GET.get("assignee", "")
    priority = request.GET.get("priority", "")
    status_filter = request.GET.get("status", "")
    if search:
        tasks = tasks.filter(Q(title__icontains=search) | Q(description__icontains=search))
    if assignee:
        tasks = tasks.filter(assignee_id=assignee)
    if priority in dict(Task.PRIORITY_CHOICES):
        tasks = tasks.filter(priority=priority)
    if status_filter in dict(Task.STATUS_CHOICES):
        tasks = tasks.filter(status=status_filter)
    members = project.memberships.select_related("user")
    return render(
        request,
        "workspace/board.html",
        {
            "project": project,
            "members": members,
            "current_project_id": project.pk,
            "search": search,
            "filters": {"assignee": assignee, "priority": priority, "status": status_filter},
            "filter_active": bool(search or assignee or priority or status_filter),
            "has_project_tasks": project.tasks.exists(),
            "has_matching_tasks": tasks.exists(),
            "columns": [
                (status, label, tasks.filter(status=status))
                for status, label in Task.STATUS_CHOICES
            ],
            "task_form": TaskForm(project=project),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def task_create(request, project_id):
    project = _member_project(request.user, project_id)
    requested_status = request.GET.get("status", Task.TODO)
    if requested_status not in dict(Task.STATUS_CHOICES):
        requested_status = Task.TODO
    form = TaskForm(
        request.POST or None,
        project=project,
        initial={"status": requested_status},
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            task = form.save(commit=False)
            task.project = project
            task.creator = request.user
            task.save()
            _activity(project, request.user, f'created “{task.title}”', task)
            _notify(task.assignee, request.user, project, Notification.ASSIGNMENT, f"assigned you “{task.title}”", task)
        messages.success(request, "Task added to the board.")
        return redirect("task_detail", project_id=project.pk, task_id=task.pk)
    return render(
        request,
        "workspace/task_form.html",
        {"form": form, "project": project, "heading": "New task", "submit_label": "Create task"},
    )


@login_required
def task_detail(request, project_id, task_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks.select_related("assignee", "creator"), pk=task_id)
    return render(
        request,
        "workspace/task_detail.html",
        {
            "project": project,
            "task": task,
            "comment_form": CommentForm(),
            "can_manage_task": _can_manage_task(request.user, task),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def task_edit(request, project_id, task_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    if not _can_manage_task(request.user, task):
        return _forbidden(request, "Only the task creator or project owner can edit task details.")
    previous_assignee = task.assignee
    previous_status = task.status
    form = TaskForm(request.POST or None, instance=task, project=project)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            updated = form.save()
            if previous_status != updated.status:
                _activity(project, request.user, f'moved “{task.title}” to {task.get_status_display()}', task)
            if previous_assignee != updated.assignee:
                _activity(project, request.user, f'updated the assignee for “{task.title}”', task)
                _notify(
                    updated.assignee,
                    request.user,
                    project,
                    Notification.ASSIGNMENT,
                    f"assigned you “{task.title}”",
                    task,
                )
        messages.success(request, "Task updated.")
        return redirect("task_detail", project_id=project.pk, task_id=task.pk)
    return render(
        request,
        "workspace/task_form.html",
        {"form": form, "project": project, "task": task, "heading": "Edit task", "submit_label": "Save changes"},
    )


@login_required
@require_POST
def task_status_update(request, project_id, task_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    status = request.POST.get("status", "")
    if status not in dict(Task.STATUS_CHOICES):
        messages.error(request, "Choose a valid task status.")
        return redirect("task_detail", project_id=project.pk, task_id=task.pk)
    if task.status != status:
        with transaction.atomic():
            task.status = status
            task.save(update_fields=["status", "updated_at"])
            _activity(project, request.user, f'moved “{task.title}” to {task.get_status_display()}', task)
        messages.success(request, "Task status updated.")
    return redirect("task_detail", project_id=project.pk, task_id=task.pk)


@login_required
@require_POST
def task_delete(request, project_id, task_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    if not _can_manage_task(request.user, task):
        return _forbidden(request, "Only the task creator or project owner can delete this task.")
    title = task.title
    with transaction.atomic():
        task.delete()
        _activity(project, request.user, f'deleted “{title}”')
    messages.success(request, "Task deleted.")
    return redirect("project_board", project_id=project.pk)


@login_required
@require_POST
def comment_create(request, project_id, task_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    form = CommentForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            comment = form.save(commit=False)
            comment.task = task
            comment.author = request.user
            comment.save()
            _activity(project, request.user, f'commented on “{task.title}”', task)
            recipients = {task.creator, task.assignee}
            for recipient in recipients:
                _notify(recipient, request.user, project, Notification.COMMENT, f"commented on “{task.title}”", task)
        messages.success(request, "Comment posted.")
    else:
        return render(
            request,
            "workspace/task_detail.html",
            {
                "project": project,
                "task": task,
                "comment_form": form,
                "can_manage_task": _can_manage_task(request.user, task),
            },
            status=400,
        )
    return redirect("task_detail", project_id=project.pk, task_id=task.pk)


@login_required
@require_http_methods(["GET", "POST"])
def comment_edit(request, project_id, task_id, comment_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    comment = get_object_or_404(task.comments, pk=comment_id)
    if comment.author_id != request.user.id:
        return _forbidden(request, "You can only edit your own comments.")
    form = CommentForm(request.POST or None, instance=comment)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            _activity(project, request.user, f'edited a comment on “{task.title}”', task)
        messages.success(request, "Comment updated.")
        return redirect("task_detail", project_id=project.pk, task_id=task.pk)
    return render(
        request,
        "workspace/comment_form.html",
        {"form": form, "project": project, "task": task, "heading": "Edit comment"},
    )


@login_required
@require_POST
def comment_delete(request, project_id, task_id, comment_id):
    project = _member_project(request.user, project_id)
    task = get_object_or_404(project.tasks, pk=task_id)
    comment = get_object_or_404(task.comments, pk=comment_id)
    if comment.author_id != request.user.id:
        return _forbidden(request, "You can only delete your own comments.")
    with transaction.atomic():
        comment.delete()
        _activity(project, request.user, f'deleted a comment on “{task.title}”', task)
    messages.success(request, "Comment deleted.")
    return redirect("task_detail", project_id=project.pk, task_id=task.pk)


@login_required
@require_http_methods(["GET", "POST"])
def project_team(request, project_id):
    project = _member_project(request.user, project_id)
    is_owner = project.owner_id == request.user.id
    invite_form = InviteForm()
    if request.method == "POST":
        if not is_owner:
            return _forbidden(request, "Only the project owner can manage membership.")
        invite_form = InviteForm(request.POST)
        if invite_form.is_valid():
            invited = invite_form.user
            with transaction.atomic():
                _, created = ProjectMembership.objects.get_or_create(
                    project=project, user=invited, defaults={"role": ProjectMembership.MEMBER}
                )
                if created:
                    _notify(invited, request.user, project, Notification.PROJECT, f"added you to {project.name}")
                    _activity(project, request.user, f"added {invited.username} to the project")
            if created:
                messages.success(request, f"{invited.username} is now a project member.")
            else:
                messages.info(request, "That person is already a member.")
            return redirect("project_team", project_id=project.pk)
    return render(
        request,
        "workspace/team.html",
        {"project": project, "memberships": project.memberships.select_related("user"), "is_owner": is_owner, "form": invite_form},
    )


@login_required
@require_POST
def member_remove(request, project_id, user_id):
    project = _member_project(request.user, project_id)
    if project.owner_id != request.user.id:
        return _forbidden(request, "Only the project owner can manage membership.")
    if user_id == project.owner_id:
        messages.error(request, "The project owner cannot be removed.")
        return redirect("project_team", project_id=project.pk)
    membership = get_object_or_404(project.memberships, user_id=user_id)
    removed_user = membership.user
    with transaction.atomic():
        project.tasks.filter(assignee=removed_user).update(assignee=None)
        Notification.objects.filter(project=project, recipient=removed_user).delete()
        membership.delete()
        _activity(project, request.user, f"removed {removed_user.username} from the project")
    messages.success(request, "Member removed from the project.")
    return redirect("project_team", project_id=project.pk)


@login_required
def notifications(request):
    items = Notification.objects.filter(
        recipient=request.user, project__memberships__user=request.user
    ).select_related("actor", "project", "task")
    return render(request, "workspace/notifications.html", {"notifications": items})


@login_required
@require_POST
def notification_open(request, notification_id):
    item = get_object_or_404(
        Notification.objects.filter(recipient=request.user, project__memberships__user=request.user),
        pk=notification_id,
    )
    item.is_read = True
    item.save(update_fields=["is_read"])
    if item.task_id:
        return redirect("task_detail", project_id=item.project_id, task_id=item.task_id)
    return redirect("project_board", project_id=item.project_id)


@login_required
@require_POST
def notifications_read_all(request):
    Notification.objects.filter(
        recipient=request.user, project__memberships__user=request.user, is_read=False
    ).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications")


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user.profile)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("profile")
    return render(request, "workspace/profile.html", {"form": form})
