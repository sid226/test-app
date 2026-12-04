from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.contrib import messages
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils import timezone
from django.views.decorators.http import require_http_methods

import bleach
import markdown

from .forms import RegistrationForm, SkillForm
from .models import AdminAccessRequest, Skill


class DashboardLoginView(LoginView):
    template_name = "dashboard/auth.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = self.request.GET.get("mode", "login")
        context["register_form"] = RegistrationForm()
        context["registered"] = self.request.GET.get("registered") == "1"
        context["admin_request_submitted"] = (
            self.request.GET.get("admin_request") == "1"
        )
        return context

    def get_success_url(self):
        if self.request.user.is_staff:
            return reverse("admin:index")
        if AdminAccessRequest.objects.filter(
            user=self.request.user,
            status=AdminAccessRequest.Status.PENDING,
        ).exists():
            return reverse("admin_access_pending")
        return reverse("overview")

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session["login_timestamp"] = timezone.now().isoformat()
        return response


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("overview")

    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            if form.cleaned_data["account_type"] == "admin":
                AdminAccessRequest.objects.create(user=user)
                return redirect(f"{reverse('login')}?admin_request=1")
        return redirect(f"{reverse('login')}?registered=1")

    return render(
        request,
        "dashboard/auth.html",
        {
            "mode": "register",
            "register_form": form,
            "form": None,
            "registered": False,
            "admin_request_submitted": False,
        },
    )


@login_required
def admin_access_pending(request):
    access_request = get_object_or_404(
        AdminAccessRequest,
        user=request.user,
    )
    if access_request.status == AdminAccessRequest.Status.APPROVED:
        return redirect("admin:index")
    if access_request.status == AdminAccessRequest.Status.REJECTED:
        return redirect("overview")

    return render(
        request,
        "dashboard/admin_access_pending.html",
        {
            "auth_user": {
                "username": request.user.get_username(),
                "display_name": request.user.get_full_name()
                or request.user.get_username(),
                "role": "user",
                "login_at": request.session.get(
                    "login_timestamp",
                    timezone.now().isoformat(),
                ),
            },
            "access_request": access_request,
        },
    )


NAV_GROUPS = [
    {
        "label": "WORKSPACE",
        "items": [
            {"label": "Overview", "slug": "overview", "icon": "M3 3h8v8H3z M13 3h8v5h-8z M13 10h8v11h-8z M3 13h8v8H3z"},
            {"label": "Skill registry", "slug": "skills", "icon": "M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21z M4 5.5V21 M8 7h8 M8 11h7"},
            {"label": "Approvals", "slug": "approvals", "icon": "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M8 12l2.5 2.5L16 9"},
            {"label": "Access control", "slug": "access", "icon": "M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4 M12 15v2"},
        ],
    },
    {
        "label": "GOVERNANCE",
        "items": [
            {"label": "Policies", "slug": "policies", "icon": "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z M9 12l2 2 4-4"},
            {"label": "Audit log", "slug": "audit", "icon": "M12 8v5l3 2 M22 12a10 10 0 1 1-3-7 M22 4v5h-5"},
            {"label": "Team", "slug": "team", "icon": "M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M20 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75"},
        ],
    },
]

SECTION_DETAILS = {
    "skills": ("Skill registry", "Review and manage approved skills across your workspaces."),
    "approvals": ("Approvals", "Review requests and keep high-impact actions under control."),
    "access": ("Access control", "Manage who can discover, approve, and use capabilities."),
    "policies": ("Policies", "Define guardrails for skills, tools, and runtime actions."),
    "audit": ("Audit log", "Trace approvals, access changes, and skill invocations."),
    "team": ("Team", "Manage workspace members and their roles."),
}

APPROVALS = [
    {
        "name": "Customer Insight Summarizer",
        "team": "Customer Success",
        "initials": "CS",
        "tone": "violet",
        "submitted": "12 min ago",
        "risk": "Medium",
        "risk_class": "warning",
    },
    {
        "name": "GitHub Issue Triage",
        "team": "Engineering",
        "initials": "EN",
        "tone": "blue",
        "submitted": "48 min ago",
        "risk": "Low",
        "risk_class": "success",
    },
    {
        "name": "Production Deploy Agent",
        "team": "Platform",
        "initials": "PL",
        "tone": "amber",
        "submitted": "2 hours ago",
        "risk": "High",
        "risk_class": "danger",
    },
]

ACTIVITIES = [
    {
        "mark": "✓",
        "tone": "green",
        "title": "Skill version approved",
        "detail": "Meeting Notes Assistant · v2.4",
        "time": "15 min ago",
    },
    {
        "mark": "!",
        "tone": "amber",
        "title": "Policy flagged an invocation",
        "detail": "External data access · blocked",
        "time": "42 min ago",
    },
    {
        "mark": "＋",
        "tone": "blue",
        "title": "New team member added",
        "detail": "Alex Morgan · Developer",
        "time": "1 hour ago",
    },
    {
        "mark": "↻",
        "tone": "violet",
        "title": "Access policy updated",
        "detail": "Engineering workspace",
        "time": "3 hours ago",
    },
]


def _dashboard_context(request, section):
    if section != "overview" and section not in SECTION_DETAILS:
        section = "overview"

    active_page, description = SECTION_DETAILS.get(
        section,
        ("Governance overview", "Keep your AI capabilities secure, compliant, and ready to use."),
    )
    pending_approvals = Skill.objects.filter(status=Skill.Status.PENDING)
    if not request.user.is_staff:
        pending_approvals = pending_approvals.filter(owner=request.user)

    return {
        "auth_user": {
            "username": request.user.get_username(),
            "display_name": request.user.get_full_name() or request.user.get_username(),
            "role": "admin" if request.user.is_staff else "user",
            "login_at": request.session.get("login_timestamp", timezone.now().isoformat()),
        },
        "nav_groups": NAV_GROUPS,
        "active_section": section,
        "active_page": active_page,
        "page_description": description,
        "pending_approval_count": pending_approvals.count(),
        "approvals": APPROVALS,
        "activities": ACTIVITIES,
        "metrics": [
            {"label": "Active skills", "value": "128", "change": "+12.8%", "detail": "vs. last month", "icon": "book", "tone": "blue", "positive": True},
            {"label": "Pending approvals", "value": "08", "change": "3 high risk", "detail": "Needs your review", "icon": "clock", "tone": "amber", "positive": False},
            {"label": "Policy violations", "value": "03", "change": "-25%", "detail": "vs. last month", "icon": "shield", "tone": "rose", "positive": True},
            {"label": "Skill invocations", "value": "24.8k", "change": "+18.4%", "detail": "this month", "icon": "activity", "tone": "violet", "positive": True},
        ],
    }


@login_required
def overview(request):
    section = request.GET.get("section", "overview")
    if section == "skills":
        return redirect("skill_registry")
    context = _dashboard_context(request, section)
    return render(request, "dashboard/overview.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def skill_registry(request):
    form = SkillForm(request.POST or None, request.FILES or None)
    form.instance.owner = request.user
    if request.method == "POST" and form.is_valid():
        skill = form.save(commit=False)
        skill.original_filename = request.FILES["uploaded_file"].name.replace(
            "\\", "/"
        ).rsplit("/", 1)[-1]
        skill.save()
        messages.success(
            request,
            f"{skill.name} v{skill.version} was submitted for admin approval.",
        )
        return redirect("skill_registry")

    skills = (
        Skill.objects.filter(owner=request.user)
        .prefetch_related("deployments")
        .select_related("approved_by")
    )
    context = _dashboard_context(request, "skills")
    context.update(
        {
            "skills": skills,
            "skill_form": form,
            "skills_count": skills.count(),
            "pending_count": skills.filter(status=Skill.Status.PENDING).count(),
            "approved_count": skills.filter(status=Skill.Status.APPROVED).count(),
        }
    )
    return render(request, "dashboard/overview.html", context)


@login_required
def skill_file(request, skill_id):
    skill = _get_accessible_skill(request, skill_id)

    response = FileResponse(
        skill.uploaded_file.open("rb"),
        as_attachment=True,
        filename=skill.original_filename,
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def skill_view(request, skill_id):
    skill = _get_accessible_skill(request, skill_id)
    if not skill.is_markdown:
        raise Http404("Only Markdown skills can be previewed.")

    with skill.uploaded_file.open("rb") as uploaded_file:
        try:
            raw_content = uploaded_file.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return HttpResponseBadRequest(
                "This Markdown file is not encoded as UTF-8."
            )

    view_mode = request.GET.get("view", "preview")
    if view_mode not in {"preview", "raw"}:
        view_mode = "preview"

    preview_html = bleach.clean(
        markdown.markdown(
            raw_content,
            extensions=["fenced_code", "sane_lists", "tables"],
        ),
        tags={
            "a",
            "blockquote",
            "br",
            "code",
            "del",
            "em",
            "h1",
            "h2",
            "h3",
            "h4",
            "hr",
            "li",
            "ol",
            "p",
            "pre",
            "strong",
            "table",
            "tbody",
            "td",
            "th",
            "thead",
            "tr",
            "ul",
        },
        attributes={"a": ["href", "title"]},
        protocols={"http", "https", "mailto"},
        strip=True,
    )

    context = {
        "skill": skill,
        "raw_content": raw_content,
        "preview_html": mark_safe(preview_html),
        "view_mode": view_mode,
    }
    template = (
        "dashboard/partials/skill_markdown_preview.html"
        if request.GET.get("fragment") == "1" and view_mode == "preview"
        else "dashboard/skill_file_view.html"
    )
    response = render(request, template, context)
    response["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'self'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def _get_accessible_skill(request, skill_id):
    if request.user.has_perm("dashboard.view_skill"):
        return get_object_or_404(Skill, pk=skill_id)
    return get_object_or_404(Skill, pk=skill_id, owner=request.user)
