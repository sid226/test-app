from django.urls import path

from . import views


urlpatterns = [
    path("accounts/login/", views.DashboardLoginView.as_view(), name="login"),
    path("accounts/register/", views.register, name="register"),
    path(
        "accounts/admin-access-pending/",
        views.admin_access_pending,
        name="admin_access_pending",
    ),
    path("skills/<int:skill_id>/view/", views.skill_view, name="skill_view"),
    path("skills/<int:skill_id>/file/", views.skill_file, name="skill_file"),
    path("skills/", views.skill_registry, name="skill_registry"),
    path("", views.overview, name="overview"),
]
