import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.text import get_valid_filename


def skill_upload_path(instance, filename):
    safe_filename = get_valid_filename(filename)
    suffix = Path(safe_filename).suffix
    stem = safe_filename[:-len(suffix)] if suffix else safe_filename
    safe_filename = f"{stem[:150]}{suffix[:20]}"
    return f"skill_uploads/user_{instance.owner_id}/{uuid.uuid4().hex}_{safe_filename}"


class Skill(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Requested"
        APPROVED = "approved", "Success"
        REJECTED = "rejected", "Needs changes"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skills",
    )
    name = models.CharField(max_length=150)
    version = models.CharField(max_length=50)
    description = models.TextField(max_length=3000)
    uploaded_file = models.FileField(
        upload_to=skill_upload_path,
        max_length=255,
        validators=[
            FileExtensionValidator(
                allowed_extensions=["md", "zip", "json", "yaml", "yml"]
            )
        ],
    )
    original_filename = models.CharField(max_length=255)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )
    review_note = models.CharField(max_length=500, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_skills",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name", "version"],
                name="unique_skill_version_per_owner",
            )
        ]

    def __str__(self):
        return f"{self.name} v{self.version}"

    @property
    def is_markdown(self):
        return self.original_filename.lower().endswith(".md")


class SkillDeployment(models.Model):
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name="deployments",
    )
    tool_name = models.CharField(max_length=120)
    environment = models.CharField(max_length=80, blank=True)
    deployed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["tool_name", "environment"]
        constraints = [
            models.UniqueConstraint(
                fields=["skill", "tool_name", "environment"],
                name="unique_skill_deployment_target",
            )
        ]

    def clean(self):
        if self.skill_id and self.skill.status != Skill.Status.APPROVED:
            raise ValidationError(
                {"skill": "Deployment targets can only be added to approved skills."}
            )

    def __str__(self):
        if self.environment:
            return f"{self.tool_name} ({self.environment})"
        return self.tool_name


class AdminAccessRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Declined"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_access_request",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_admin_access_requests",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["requested_at"]

    def __str__(self):
        return f"Admin access request: {self.user.get_username()} ({self.get_status_display()})"
