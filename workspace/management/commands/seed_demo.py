from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from workspace.models import (
    Notification,
    Project,
    ProjectActivity,
    ProjectMembership,
    Task,
    TaskComment,
)

User = get_user_model()


class Command(BaseCommand):
    help = "Create or refresh FORMA's local sample workspace and demo users."

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}
        for username, email, display_name in [
            ("alex", "alex@example.com", "Alex Morgan"),
            ("sam", "sam@example.com", "Sam Rivera"),
            ("jules", "jules@example.com", "Jules Park"),
        ]:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "first_name": display_name.split()[0], "last_name": display_name.split()[-1]},
            )
            if created:
                user.set_password("forma-demo")
                user.save()
            user.email = email
            user.profile.display_name = display_name
            user.profile.save()
            users[username] = user

        project, _ = Project.objects.get_or_create(
            name="Studio refresh",
            owner=users["alex"],
            defaults={
                "description": "A calmer, clearer home for the studio's next chapter.",
                "color": "#4059d8",
            },
        )
        for username, role in [("alex", ProjectMembership.OWNER), ("sam", ProjectMembership.MEMBER), ("jules", ProjectMembership.MEMBER)]:
            ProjectMembership.objects.get_or_create(
                project=project, user=users[username], defaults={"role": role}
            )

        task_specs = [
            ("Set the visual direction", Task.DONE, "high", "sam", 3),
            ("Map the client handoff", Task.IN_PROGRESS, "medium", "alex", 1),
            ("Write the launch checklist", Task.TODO, "low", "jules", 4),
            ("Gather team feedback", Task.TODO, "medium", None, -2),
        ]
        tasks = {}
        for title, status, priority, assignee, offset in task_specs:
            task, _ = Task.objects.get_or_create(
                project=project,
                title=title,
                defaults={
                    "status": status,
                    "priority": priority,
                    "assignee": users.get(assignee),
                    "creator": users["alex"],
                    "description": "A small, focused next step to keep the project moving.",
                    "due_date": timezone.localdate() + timedelta(days=offset),
                },
            )
            tasks[title] = task

        comment_specs = [
            (tasks["Set the visual direction"], users["sam"], "Pulled together a few options. The quieter palette feels right."),
            (tasks["Map the client handoff"], users["alex"], "I'll share a first pass for everyone to review tomorrow."),
        ]
        for task, author, body in comment_specs:
            TaskComment.objects.get_or_create(task=task, author=author, body=body)
        ProjectActivity.objects.get_or_create(
            project=project,
            actor=users["alex"],
            message="created the project",
        )
        ProjectActivity.objects.get_or_create(
            project=project,
            actor=users["sam"],
            task=tasks["Set the visual direction"],
            message="finished “Set the visual direction”",
        )
        Notification.objects.get_or_create(
            recipient=users["alex"],
            actor=users["sam"],
            project=project,
            task=tasks["Map the client handoff"],
            kind=Notification.COMMENT,
            message='commented on “Map the client handoff”',
        )
        Notification.objects.get_or_create(
            recipient=users["jules"],
            actor=users["alex"],
            project=project,
            task=tasks["Write the launch checklist"],
            kind=Notification.ASSIGNMENT,
            message='assigned you “Write the launch checklist”',
        )
        self.stdout.write(self.style.SUCCESS("Demo workspace is ready."))
        self.stdout.write("Sign in as alex, sam, or jules with password: forma-demo")
