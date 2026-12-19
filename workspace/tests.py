from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from .forms import TaskForm
from .models import Notification, Project, ProjectMembership, Task, TaskComment

User = get_user_model()


class WorkspacePermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", email="owner@example.com", password="secure-pass-123")
        self.member = User.objects.create_user(username="member", email="member@example.com", password="secure-pass-123")
        self.outsider = User.objects.create_user(
            username="outsider", email="outsider@example.com", password="secure-pass-123"
        )
        self.project = Project.objects.create(name="Private project", owner=self.owner)
        ProjectMembership.objects.create(project=self.project, user=self.owner, role=ProjectMembership.OWNER)
        ProjectMembership.objects.create(project=self.project, user=self.member)
        self.task = Task.objects.create(project=self.project, title="Visible task", creator=self.owner)

    def test_workspace_requires_authentication(self):
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_non_member_cannot_open_project_or_task(self):
        self.client.force_login(self.outsider)
        board_response = self.client.get(reverse("project_board", args=[self.project.pk]))
        self.assertEqual(board_response.status_code, 404)
        self.assertContains(board_response, "Page not found.", status_code=404)
        self.assertEqual(
            self.client.get(reverse("task_detail", args=[self.project.pk, self.task.pk])).status_code, 404
        )
        self.assertEqual(
            self.client.post(
                reverse("task_status_update", args=[self.project.pk, self.task.pk]), {"status": Task.DONE}
            ).status_code,
            404,
        )

    def test_unknown_url_uses_branded_not_found_page(self):
        response = self.client.get("/not-a-real-page/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found.", status_code=404)

    def test_task_assignee_must_be_a_project_member(self):
        form = TaskForm(
            data={"title": "Outsider assignment", "assignee": self.outsider.pk, "status": Task.TODO, "priority": Task.MEDIUM},
            project=self.project,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("assignee", form.errors)

    def test_only_owner_can_invite_existing_users(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("project_team", args=[self.project.pk]), {"identifier": "outsider"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ProjectMembership.objects.filter(project=self.project, user=self.outsider).exists())

    def test_owner_can_invite_by_email_and_duplicate_membership_is_safe(self):
        self.client.force_login(self.owner)
        url = reverse("project_team", args=[self.project.pk])
        response = self.client.post(url, {"identifier": self.outsider.email})
        self.assertRedirects(response, url)
        self.assertTrue(ProjectMembership.objects.filter(project=self.project, user=self.outsider).exists())
        self.assertTrue(
            Notification.objects.filter(
                project=self.project, recipient=self.outsider, kind=Notification.PROJECT
            ).exists()
        )
        self.client.post(url, {"identifier": self.outsider.username})
        self.assertEqual(ProjectMembership.objects.filter(project=self.project, user=self.outsider).count(), 1)

    def test_project_creation_makes_creator_an_owner_member(self):
        self.client.force_login(self.outsider)
        response = self.client.post(
            reverse("project_create"),
            {"name": "Planning", "description": "A shared place.", "color": "#4059d8"},
        )
        project = Project.objects.get(name="Planning")
        self.assertRedirects(response, reverse("project_board", args=[project.pk]))
        self.assertEqual(project.owner, self.outsider)
        self.assertTrue(
            ProjectMembership.objects.filter(
                project=project, user=self.outsider, role=ProjectMembership.OWNER
            ).exists()
        )
        self.assertTrue(project.activities.filter(actor=self.outsider).exists())

    def test_invalid_project_form_keeps_entered_values_and_errors(self):
        self.client.force_login(self.outsider)
        response = self.client.post(
            reverse("project_create"),
            {"name": "", "description": "Keep this text", "color": "#zzzzzz"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Keep this text")
        self.assertContains(response, "Choose a valid six-digit hex color.")
        self.assertFalse(Project.objects.filter(description="Keep this text").exists())

    def test_member_can_create_assign_update_and_comment_task(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("task_create", args=[self.project.pk]),
            {
                "title": "Ship the first draft",
                "description": "Share a reviewable version.",
                "status": Task.TODO,
                "priority": Task.HIGH,
                "assignee": self.owner.pk,
                "due_date": "",
            },
        )
        task = Task.objects.get(title="Ship the first draft")
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, task.pk]))
        self.assertTrue(
            Notification.objects.filter(recipient=self.owner, task=task, kind=Notification.ASSIGNMENT).exists()
        )

        response = self.client.post(
            reverse("comment_create", args=[self.project.pk, task.pk]), {"body": "Ready for review."}
        )
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, task.pk]))
        self.assertTrue(TaskComment.objects.filter(task=task, author=self.member).exists())
        self.assertTrue(
            Notification.objects.filter(recipient=self.owner, task=task, kind=Notification.COMMENT).exists()
        )

        response = self.client.post(
            reverse("task_status_update", args=[self.project.pk, task.pk]),
            {"status": Task.IN_PROGRESS},
        )
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, task.pk]))
        task.refresh_from_db()
        self.assertEqual(task.status, Task.IN_PROGRESS)
        self.assertTrue(self.project.activities.filter(message__contains="moved").exists())

    def test_member_cannot_edit_or_delete_another_members_task(self):
        self.client.force_login(self.member)
        edit_url = reverse("task_edit", args=[self.project.pk, self.task.pk])
        delete_url = reverse("task_delete", args=[self.project.pk, self.task.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(self.client.post(edit_url, {"title": "Changed"}).status_code, 403)
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertTrue(Task.objects.filter(pk=self.task.pk).exists())

    def test_status_update_is_post_only_and_validated(self):
        url = reverse("task_status_update", args=[self.project.pk, self.task.pk])
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, {"status": "not-a-status"})
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, self.task.pk]))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.TODO)

    def test_owner_can_edit_and_delete_task(self):
        self.client.force_login(self.owner)
        edit_response = self.client.post(
            reverse("task_edit", args=[self.project.pk, self.task.pk]),
            {
                "title": "Updated task",
                "description": "",
                "status": Task.TODO,
                "assignee": "",
                "priority": Task.MEDIUM,
                "due_date": "",
            },
        )
        self.assertRedirects(edit_response, reverse("task_detail", args=[self.project.pk, self.task.pk]))
        self.assertTrue(Task.objects.filter(pk=self.task.pk, title="Updated task").exists())
        delete_response = self.client.post(reverse("task_delete", args=[self.project.pk, self.task.pk]))
        self.assertRedirects(delete_response, reverse("project_board", args=[self.project.pk]))
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())

    def test_owner_can_remove_member_and_related_assignments_are_cleared(self):
        self.task.assignee = self.member
        self.task.save()
        self.client.force_login(self.owner)
        response = self.client.post(reverse("member_remove", args=[self.project.pk, self.member.pk]))
        self.assertRedirects(response, reverse("project_team", args=[self.project.pk]))
        self.assertFalse(ProjectMembership.objects.filter(project=self.project, user=self.member).exists())
        self.task.refresh_from_db()
        self.assertIsNone(self.task.assignee)

    def test_invalid_comment_preserves_entered_text_and_validation_error(self):
        self.client.force_login(self.member)
        text = "x" * 3001
        response = self.client.post(
            reverse("comment_create", args=[self.project.pk, self.task.pk]), {"body": text}
        )
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, text, status_code=400)
        self.assertContains(response, "Ensure this value has at most 3000 characters", status_code=400)

    def test_missing_csrf_token_rejects_write(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        response = client.post(reverse("task_status_update", args=[self.project.pk, self.task.pk]), {"status": Task.DONE})
        self.assertEqual(response.status_code, 403)

    def test_notification_link_marks_only_recipient_notification_read(self):
        notification = Notification.objects.create(
            recipient=self.member,
            actor=self.owner,
            project=self.project,
            task=self.task,
            kind=Notification.COMMENT,
            message="A teammate commented.",
        )
        self.client.force_login(self.member)
        response = self.client.post(reverse("notification_open", args=[notification.pk]))
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, self.task.pk]))
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_unread_count_decreases_after_opening_notification(self):
        notification = Notification.objects.create(
            recipient=self.member,
            actor=self.owner,
            project=self.project,
            task=self.task,
            kind=Notification.ASSIGNMENT,
            message="You have been assigned a task.",
        )
        self.client.force_login(self.member)
        inbox = self.client.get(reverse("notifications"))
        self.assertEqual(inbox.context["unread_notification_count"], 1)
        self.client.post(reverse("notification_open", args=[notification.pk]))
        inbox = self.client.get(reverse("notifications"))
        self.assertEqual(inbox.context["unread_notification_count"], 0)

    def test_open_notification_is_post_only(self):
        notification = Notification.objects.create(
            recipient=self.member,
            actor=self.owner,
            project=self.project,
            task=self.task,
            kind=Notification.COMMENT,
            message="A teammate commented.",
        )
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("notification_open", args=[notification.pk])).status_code, 405)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_mark_all_read_is_post_only_and_scoped_to_membership(self):
        visible = Notification.objects.create(
            recipient=self.member,
            actor=self.owner,
            project=self.project,
            task=self.task,
            kind=Notification.COMMENT,
            message="Visible update.",
        )
        self.client.force_login(self.member)
        url = reverse("notifications_read_all")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        visible.refresh_from_db()
        self.assertTrue(visible.is_read)

    def test_user_cannot_open_another_recipients_notification(self):
        notification = Notification.objects.create(
            recipient=self.owner,
            actor=self.member,
            project=self.project,
            task=self.task,
            kind=Notification.COMMENT,
            message="Private update.",
        )
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse("notification_open", args=[notification.pk])).status_code, 404)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_comment_author_can_edit_but_another_member_cannot(self):
        comment = TaskComment.objects.create(task=self.task, author=self.owner, body="Original.")
        self.client.force_login(self.member)
        self.assertEqual(
            self.client.post(
                reverse("comment_edit", args=[self.project.pk, self.task.pk, comment.pk]),
                {"body": "Changed."},
            ).status_code,
            403,
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("comment_edit", args=[self.project.pk, self.task.pk, comment.pk]),
            {"body": "Changed."},
        )
        self.assertRedirects(response, reverse("task_detail", args=[self.project.pk, self.task.pk]))
        comment.refresh_from_db()
        self.assertEqual(comment.body, "Changed.")

    def test_member_pages_render(self):
        self.client.force_login(self.owner)
        paths = [
            reverse("dashboard"),
            reverse("project_board", args=[self.project.pk]),
            reverse("project_team", args=[self.project.pk]),
            reverse("task_create", args=[self.project.pk]),
            reverse("task_detail", args=[self.project.pk, self.task.pk]),
            reverse("task_edit", args=[self.project.pk, self.task.pk]),
            reverse("notifications"),
            reverse("profile"),
        ]
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_board_filter_has_a_clear_no_results_state(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("project_board", args=[self.project.pk]), {"q": "no matching task"})
        self.assertContains(response, "No tasks match these filters.")
        self.assertContains(response, "Clear filters")

    def test_board_displays_an_initial_task_empty_state(self):
        project = Project.objects.create(name="New project", owner=self.owner)
        ProjectMembership.objects.create(project=project, user=self.owner, role=ProjectMembership.OWNER)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("project_board", args=[project.pk]))
        self.assertContains(response, "Start with a task.")
        self.assertContains(response, "Create your first task")

    def test_task_card_uses_singular_comment_label(self):
        TaskComment.objects.create(task=self.task, author=self.owner, body="A note.")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("project_board", args=[self.project.pk]))
        self.assertContains(response, "1 comment")
        self.assertNotContains(response, "1 comments")


class RegistrationTests(TestCase):
    def test_registration_creates_profile_and_signs_user_in(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "new-person",
                "email": "new@example.com",
                "display_name": "New Person",
                "password1": "A-strong-example-password-48",
                "password2": "A-strong-example-password-48",
            },
        )
        user = User.objects.get(username="new-person")
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(user.profile.display_name, "New Person")
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_registration_rejects_duplicate_email_case_insensitively(self):
        User.objects.create_user(username="existing", email="same@example.com", password="secure-pass-123")
        response = self.client.post(
            reverse("register"),
            {
                "username": "another",
                "email": "SAME@example.com",
                "display_name": "Another",
                "password1": "A-strong-example-password-48",
                "password2": "A-strong-example-password-48",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account already uses this email address.")
        self.assertFalse(User.objects.filter(username="another").exists())


class DemoCommandTests(TestCase):
    def test_demo_seed_can_run_twice_without_duplicates(self):
        call_command("seed_demo", verbosity=0)
        call_command("seed_demo", verbosity=0)
        self.assertEqual(User.objects.count(), 3)
        self.assertEqual(Project.objects.count(), 1)
        self.assertEqual(Task.objects.count(), 4)
        self.assertEqual(TaskComment.objects.count(), 2)
        self.assertEqual(Notification.objects.count(), 2)
