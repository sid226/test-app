import tempfile
from io import StringIO
from unittest.mock import Mock

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.test.utils import override_settings

from .admin import AdminAccessRequestAdmin, SkillAdmin
from .demo_accounts import (
    DEMO_ADMIN_PASSWORD,
    DEMO_ADMIN_USERNAME,
    DEMO_USER_PASSWORD,
    DEMO_USER_USERNAME,
)
from .models import AdminAccessRequest, Skill, SkillDeployment


User = get_user_model()


class AuthenticationFlowTests(TestCase):
    def test_registration_form_offers_regular_user_and_admin_choices(self):
        response = self.client.get(reverse("register"))

        self.assertContains(response, 'name="account_type"')
        self.assertContains(response, "Regular user")
        self.assertContains(response, "Admin")
        self.assertContains(response, "approval is required")

    def test_dashboard_redirects_anonymous_users_to_login(self):
        response = self.client.get(reverse("overview"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('overview')}",
        )

    def test_registration_creates_standard_user_and_redirects_to_login(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Avery Example",
                "username": "avery",
                "email": "avery@example.com",
                "account_type": "user",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            },
        )

        user = User.objects.get(username="avery")
        self.assertFalse(user.is_staff)
        self.assertFalse(AdminAccessRequest.objects.filter(user=user).exists())
        self.assertTrue(user.check_password("StrongPassword123!"))
        self.assertRedirects(response, f"{reverse('login')}?registered=1")

    def test_admin_registration_creates_request_without_granting_admin(self):
        response = self.client.post(
            reverse("register"),
            {
                "first_name": "Admin Applicant",
                "username": "admin-applicant",
                "email": "applicant@example.com",
                "account_type": "admin",
                "password1": "StrongPassword123!",
                "password2": "StrongPassword123!",
            },
        )

        user = User.objects.get(username="admin-applicant")
        access_request = AdminAccessRequest.objects.get(user=user)
        self.assertFalse(user.is_staff)
        self.assertEqual(access_request.status, AdminAccessRequest.Status.PENDING)
        self.assertRedirects(
            response,
            f"{reverse('login')}?admin_request=1",
        )

        login_response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "StrongPassword123!"},
        )
        self.assertRedirects(login_response, reverse("admin_access_pending"))
        self.assertContains(
            self.client.get(reverse("admin_access_pending")),
            "Waiting for approval",
        )

    def test_admin_login_redirects_to_django_admin(self):
        user = User.objects.create_superuser(
            username="workspace-admin",
            email="admin@example.com",
            password="StrongPassword123!",
        )

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "StrongPassword123!"},
        )

        self.assertRedirects(response, reverse("admin:index"))

    def test_regular_user_login_redirects_to_user_dashboard(self):
        user = User.objects.create_user(
            username="workspace-member",
            password="StrongPassword123!",
        )

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "StrongPassword123!"},
        )

        self.assertRedirects(response, reverse("overview"))

    def test_logout_ends_server_session(self):
        user = User.objects.create_user(
            username="member",
            password="StrongPassword123!",
        )
        self.client.force_login(user)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        dashboard = self.client.get(reverse("overview"))
        self.assertRedirects(
            dashboard,
            f"{reverse('login')}?next={reverse('overview')}",
        )


class SkillRegistryTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_dir.cleanup)
        self.user = User.objects.create_user(
            username="skill-author",
            password="StrongPassword123!",
        )
        self.client.force_login(self.user)

    def upload_skill(self, **overrides):
        data = {
            "name": "Meeting Notes",
            "version": "1.0.0",
            "description": "Summarizes meeting notes into action items.",
            "uploaded_file": SimpleUploadedFile(
                "SKILL.md",
                b"# Meeting Notes",
                content_type="text/markdown",
            ),
        }
        data.update(overrides)
        return self.client.post(reverse("skill_registry"), data)

    def test_user_upload_is_owned_and_waits_for_admin_approval(self):
        response = self.upload_skill()

        skill = Skill.objects.get(name="Meeting Notes")
        self.assertRedirects(response, reverse("skill_registry"))
        self.assertEqual(skill.owner, self.user)
        self.assertEqual(skill.status, Skill.Status.PENDING)
        self.assertEqual(skill.version, "1.0.0")
        self.assertEqual(skill.original_filename, "SKILL.md")

    def test_duplicate_skill_name_and_version_is_rejected(self):
        self.upload_skill()

        response = self.upload_skill()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Skill.objects.count(), 1)
        self.assertContains(response, "Use a new version number")

    def test_user_sees_approval_status_and_tool_deployments(self):
        skill = Skill.objects.create(
            owner=self.user,
            name="Meeting Notes",
            version="1.0.0",
            description="Summarizes meeting notes.",
            uploaded_file=SimpleUploadedFile("SKILL.md", b"# Notes"),
            original_filename="SKILL.md",
            status=Skill.Status.APPROVED,
        )
        SkillDeployment.objects.create(
            skill=skill,
            tool_name="Internal Assistant",
            environment="Production",
        )

        response = self.client.get(reverse("skill_registry"))

        self.assertContains(response, "Success")
        self.assertContains(response, "Internal Assistant")
        self.assertContains(response, "Production")

    def test_admin_can_approve_a_submitted_skill(self):
        skill = Skill.objects.create(
            owner=self.user,
            name="Meeting Notes",
            version="1.0.0",
            description="Summarizes meeting notes.",
            uploaded_file=SimpleUploadedFile("SKILL.md", b"# Notes"),
            original_filename="SKILL.md",
        )
        reviewer = User.objects.create_superuser(
            username="reviewer",
            email="reviewer@example.com",
            password="StrongPassword123!",
        )
        request = RequestFactory().post("/")
        request.user = reviewer
        request._messages = Mock()
        model_admin = SkillAdmin(Skill, admin.site)

        model_admin.approve_skills(request, Skill.objects.filter(pk=skill.pk))

        skill.refresh_from_db()
        self.assertEqual(skill.status, Skill.Status.APPROVED)
        self.assertEqual(skill.approved_by, reviewer)
        self.assertIsNotNone(skill.reviewed_at)

    def test_admin_access_approval_grants_admin_dashboard_permissions(self):
        user = User.objects.create_user(
            username="approved-admin",
            password="StrongPassword123!",
        )
        access_request = AdminAccessRequest.objects.create(user=user)
        reviewer = User.objects.create_superuser(
            username="admin-reviewer",
            email="admin-reviewer@example.com",
            password="StrongPassword123!",
        )
        request = RequestFactory().post("/")
        request.user = reviewer
        request._messages = Mock()
        model_admin = AdminAccessRequestAdmin(AdminAccessRequest, admin.site)

        model_admin.approve_requests(
            request,
            AdminAccessRequest.objects.filter(pk=access_request.pk),
        )

        user.refresh_from_db()
        access_request.refresh_from_db()
        self.assertTrue(user.is_staff)
        self.assertTrue(user.has_perm("dashboard.change_skill"))
        self.assertTrue(user.has_perm("dashboard.add_skilldeployment"))
        self.assertEqual(access_request.status, AdminAccessRequest.Status.APPROVED)

        self.client.logout()
        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "StrongPassword123!"},
        )
        self.assertRedirects(response, reverse("admin:index"))

    def test_deployment_requires_approved_skill(self):
        skill = Skill.objects.create(
            owner=self.user,
            name="Meeting Notes",
            version="1.0.0",
            description="Summarizes meeting notes.",
            uploaded_file=SimpleUploadedFile("SKILL.md", b"# Notes"),
            original_filename="SKILL.md",
        )
        deployment = SkillDeployment(
            skill=skill,
            tool_name="Internal Assistant",
            environment="Production",
        )

        with self.assertRaises(ValidationError):
            deployment.full_clean()

    def test_user_only_sees_their_own_skills(self):
        other_user = User.objects.create_user(
            username="another-author",
            password="StrongPassword123!",
        )
        Skill.objects.create(
            owner=other_user,
            name="Private Skill",
            version="1",
            description="Not owned by the current user.",
            uploaded_file=SimpleUploadedFile("private.md", b"private"),
            original_filename="private.md",
        )

        response = self.client.get(reverse("skill_registry"))

        self.assertNotContains(response, "Private Skill")

    def test_owner_can_download_uploaded_file(self):
        self.upload_skill()
        skill = Skill.objects.get(name="Meeting Notes")

        response = self.client.get(
            reverse("skill_file", kwargs={"skill_id": skill.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"# Meeting Notes")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="SKILL.md"')

    def test_owner_can_preview_and_view_raw_markdown(self):
        markdown_body = (
            "# Workflow guide\n\n"
            "Use **approved skills** carefully.\n\n"
            "<script>alert('unsafe')</script>\n\n"
            "[unsafe](javascript:alert('unsafe'))"
        )
        self.upload_skill(
            uploaded_file=SimpleUploadedFile(
                "SKILL.md",
                markdown_body.encode("utf-8"),
                content_type="text/markdown",
            )
        )
        skill = Skill.objects.get(name="Meeting Notes")
        view_url = reverse("skill_view", kwargs={"skill_id": skill.pk})

        preview = self.client.get(view_url)

        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, "<h1>Workflow guide</h1>")
        self.assertContains(preview, "<strong>approved skills</strong>")
        self.assertNotContains(preview, "<script>")
        self.assertNotContains(preview, 'href="javascript:')
        self.assertContains(preview, "Raw")
        self.assertContains(preview, "Download file")

        raw = self.client.get(view_url, {"view": "raw"})

        self.assertEqual(raw.status_code, 200)
        self.assertContains(raw, "&lt;script&gt;alert(&#x27;unsafe&#x27;)&lt;/script&gt;")
        self.assertContains(raw, "# Workflow guide")
        self.assertContains(raw, "Preview")

    def test_preview_fragment_is_sanitized_and_suitable_for_modal(self):
        self.upload_skill(
            uploaded_file=SimpleUploadedFile(
                "SKILL.md",
                b"# Modal preview\n\n<script>alert('unsafe')</script>",
                content_type="text/markdown",
            )
        )
        skill = Skill.objects.get(name="Meeting Notes")

        response = self.client.get(
            reverse("skill_view", kwargs={"skill_id": skill.pk}),
            {"fragment": "1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<!doctype html>")
        self.assertContains(response, "<h1>Modal preview</h1>")
        self.assertNotContains(response, "<script>")
        self.assertContains(response, "?view=raw")

    def test_registry_contains_same_page_preview_modal_trigger(self):
        self.upload_skill()

        response = self.client.get(reverse("skill_registry"))

        self.assertContains(response, 'class="skill-preview-modal"')
        self.assertContains(response, 'class="skill-file-link skill-preview-trigger"')
        self.assertContains(response, "data-preview-url=")

    def test_non_markdown_skill_cannot_use_markdown_viewer(self):
        self.upload_skill(
            uploaded_file=SimpleUploadedFile(
                "skill.zip",
                b"zip contents",
                content_type="application/zip",
            )
        )
        skill = Skill.objects.get(name="Meeting Notes")

        response = self.client.get(
            reverse("skill_view", kwargs={"skill_id": skill.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_other_users_cannot_view_markdown(self):
        self.upload_skill()
        skill = Skill.objects.get(name="Meeting Notes")
        other_user = User.objects.create_user(
            username="markdown-reader",
            password="StrongPassword123!",
        )
        self.client.force_login(other_user)

        response = self.client.get(
            reverse("skill_view", kwargs={"skill_id": skill.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_other_users_cannot_download_uploaded_file(self):
        self.upload_skill()
        skill = Skill.objects.get(name="Meeting Notes")
        other_user = User.objects.create_user(
            username="another-member",
            password="StrongPassword123!",
        )
        self.client.force_login(other_user)

        response = self.client.get(
            reverse("skill_file", kwargs={"skill_id": skill.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_staff_without_skill_permission_cannot_download_others_files(self):
        self.upload_skill()
        skill = Skill.objects.get(name="Meeting Notes")
        staff_user = User.objects.create_user(
            username="staff-without-skill-permission",
            password="StrongPassword123!",
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(
            reverse("skill_file", kwargs={"skill_id": skill.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_upload_rejects_unsupported_file_extensions(self):
        response = self.upload_skill(
            uploaded_file=SimpleUploadedFile(
                "payload.exe",
                b"not a skill file",
                content_type="application/octet-stream",
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Skill.objects.exists())
        self.assertContains(response, "extension")

    def test_upload_rejects_files_over_ten_megabytes(self):
        response = self.upload_skill(
            uploaded_file=SimpleUploadedFile(
                "large.md",
                b"x" * (10 * 1024 * 1024 + 1),
                content_type="text/markdown",
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Skill.objects.exists())
        self.assertContains(response, "10 MB or smaller")


class SkillApprovalWorkflowTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media_dir.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media_dir.cleanup)

        with override_settings(DEBUG=True):
            call_command("create_demo_users", stdout=StringIO())
        self.user_client = Client()
        self.admin_client = Client()

    def test_default_user_upload_admin_approval_and_user_success_status(self):
        login_response = self.user_client.post(
            reverse("login"),
            {
                "username": DEMO_USER_USERNAME,
                "password": DEMO_USER_PASSWORD,
            },
        )
        self.assertRedirects(login_response, reverse("overview"))

        upload_response = self.user_client.post(
            reverse("skill_registry"),
            {
                "name": "E2E Demo Skill",
                "version": "1.0.0",
                "description": "Skill uploaded by the demo account for workflow verification.",
                "uploaded_file": SimpleUploadedFile(
                    "skill.md",
                    b"# E2E Demo Skill\n\nA workflow test skill.",
                    content_type="text/markdown",
                ),
            },
        )
        self.assertRedirects(upload_response, reverse("skill_registry"))

        skill = Skill.objects.get(name="E2E Demo Skill")
        self.assertEqual(skill.owner.username, DEMO_USER_USERNAME)
        self.assertEqual(skill.status, Skill.Status.PENDING)
        requested_page = self.user_client.get(reverse("skill_registry"))
        self.assertContains(requested_page, "E2E Demo Skill")
        self.assertContains(requested_page, "Requested")

        admin_login_response = self.admin_client.post(
            reverse("login"),
            {
                "username": DEMO_ADMIN_USERNAME,
                "password": DEMO_ADMIN_PASSWORD,
            },
        )
        self.assertRedirects(admin_login_response, reverse("admin:index"))

        approval_list_url = reverse("admin:dashboard_skill_changelist")
        approval_list = self.admin_client.get(approval_list_url)
        self.assertContains(approval_list, "E2E Demo Skill")
        self.assertContains(approval_list, "Requested")

        approve_response = self.admin_client.post(
            approval_list_url,
            {
                "action": "approve_skills",
                "_selected_action": str(skill.pk),
                "index": "0",
            },
        )
        self.assertEqual(approve_response.status_code, 302)

        skill.refresh_from_db()
        self.assertEqual(skill.status, Skill.Status.APPROVED)
        self.assertEqual(skill.approved_by.username, DEMO_ADMIN_USERNAME)

        user_relogin_response = self.user_client.post(
            reverse("login"),
            {
                "username": DEMO_USER_USERNAME,
                "password": DEMO_USER_PASSWORD,
            },
        )
        self.assertRedirects(user_relogin_response, reverse("overview"))
        success_page = self.user_client.get(reverse("skill_registry"))
        self.assertContains(success_page, "E2E Demo Skill")
        self.assertContains(success_page, "Success")
