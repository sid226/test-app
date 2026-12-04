from django.contrib import admin, messages
from django.contrib.auth.models import Permission
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import AdminAccessRequest, Skill, SkillDeployment


class SkillDeploymentInline(admin.TabularInline):
    model = SkillDeployment
    extra = 0


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "version",
        "owner",
        "status",
        "created_at",
        "reviewed_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("name", "owner__username", "owner__email")
    readonly_fields = (
        "owner",
        "status",
        "original_filename",
        "file_download",
        "created_at",
        "approved_by",
        "reviewed_at",
    )
    exclude = ("uploaded_file",)
    inlines = [SkillDeploymentInline]
    actions = ("approve_skills", "request_skill_changes")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Uploaded skill file")
    def file_download(self, obj):
        if not obj or not obj.pk:
            return "No file uploaded"
        return format_html(
            '<a href="{}">Download {}</a>',
            reverse("skill_file", args=[obj.pk]),
            obj.original_filename,
        )

    @admin.action(description="Approve selected skills")
    def approve_skills(self, request, queryset):
        for skill in queryset:
            skill.status = Skill.Status.APPROVED
            skill.review_note = ""
            skill.approved_by = request.user
            skill.reviewed_at = timezone.now()
            skill.save(
                update_fields=[
                    "status",
                    "review_note",
                    "approved_by",
                    "reviewed_at",
                ]
            )
        self.message_user(
            request,
            "Selected skills were approved.",
            messages.SUCCESS,
        )

    @admin.action(description="Mark selected skills as needing changes")
    def request_skill_changes(self, request, queryset):
        for skill in queryset:
            skill.status = Skill.Status.REJECTED
            skill.approved_by = request.user
            skill.reviewed_at = timezone.now()
            skill.save(
                update_fields=["status", "approved_by", "reviewed_at"]
            )
        self.message_user(
            request,
            "Selected skills were marked as needing changes.",
            messages.WARNING,
        )


@admin.register(SkillDeployment)
class SkillDeploymentAdmin(admin.ModelAdmin):
    list_display = ("skill", "tool_name", "environment", "deployed_at")
    search_fields = ("skill__name", "tool_name", "environment")


@admin.register(AdminAccessRequest)
class AdminAccessRequestAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "requested_at", "reviewed_by", "reviewed_at")
    list_filter = ("status", "requested_at")
    search_fields = ("user__username", "user__email", "user__first_name")
    readonly_fields = ("user", "status", "requested_at", "reviewed_by", "reviewed_at")
    actions = ("approve_requests", "decline_requests")

    required_permission_codenames = (
        "view_skill",
        "change_skill",
        "view_skilldeployment",
        "add_skilldeployment",
        "change_skilldeployment",
    )

    def has_add_permission(self, request):
        return False

    @admin.action(description="Approve selected admin access requests")
    @transaction.atomic
    def approve_requests(self, request, queryset):
        permissions = Permission.objects.filter(
            content_type__app_label="dashboard",
            codename__in=self.required_permission_codenames,
        )
        if permissions.count() != len(self.required_permission_codenames):
            raise RuntimeError("Required dashboard permissions are missing.")

        for access_request in queryset.select_related("user"):
            access_request.user.is_staff = True
            access_request.user.save(update_fields=["is_staff"])
            access_request.user.user_permissions.add(*permissions)
            access_request.status = AdminAccessRequest.Status.APPROVED
            access_request.reviewed_by = request.user
            access_request.reviewed_at = timezone.now()
            access_request.save(
                update_fields=["status", "reviewed_by", "reviewed_at"]
            )
        self.message_user(
            request,
            "Selected admin access requests were approved.",
            messages.SUCCESS,
        )

    @admin.action(description="Decline selected admin access requests")
    @transaction.atomic
    def decline_requests(self, request, queryset):
        for access_request in queryset:
            access_request.status = AdminAccessRequest.Status.REJECTED
            access_request.reviewed_by = request.user
            access_request.reviewed_at = timezone.now()
            access_request.save(
                update_fields=["status", "reviewed_by", "reviewed_at"]
            )
        self.message_user(
            request,
            "Selected admin access requests were declined.",
            messages.WARNING,
        )
