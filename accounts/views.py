"""Authentication and role dashboard views for Phase 1."""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from academics.models import Course, Department, Subject, Syllabus
from qpaper.models import GeneratedPaper, Question

from .decorators import role_required
from .forms import StyledLoginForm, StyledPasswordChangeForm
from .models import User

ROLE_DASHBOARD_MAP = {
    User.Role.ADMIN: "accounts:admin_dashboard",
    User.Role.COLLEGE: "accounts:college_dashboard",
    User.Role.STAFF: "accounts:staff_dashboard",
    User.Role.STUDENT: "accounts:student_dashboard",
}


def _dashboard_url_for(user: User) -> str:
    return reverse(ROLE_DASHBOARD_MAP.get(user.role, "accounts:login"))


def _academic_counts() -> dict:
    return {
        "department_count": Department.objects.count(),
        "course_count": Course.objects.count(),
        "subject_count": Subject.objects.count(),
        "syllabus_count": Syllabus.objects.count(),
    }


def home_view(request):
    """Send authenticated users to their role dashboard and guests to login."""
    if request.user.is_authenticated:
        return redirect(_dashboard_url_for(request.user))
    return redirect("accounts:login")


def login_view(request):
    """Authenticate a user and redirect to a safe destination or role dashboard."""
    if request.user.is_authenticated:
        return redirect(_dashboard_url_for(request.user))

    next_url = request.GET.get("next") or request.POST.get("next") or ""
    form = StyledLoginForm(request, data=request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f"Welcome back, {user.get_display_name()}.")

        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect(_dashboard_url_for(user))

    return render(
        request,
        "accounts/login.html",
        {"form": form, "next": next_url},
    )


@require_POST
def logout_view(request):
    """Log out using POST to prevent cross-site logout triggers."""
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


@login_required
def dashboard_redirect_view(request):
    """Dispatch /dashboard/ to the signed-in user's role dashboard."""
    return redirect(_dashboard_url_for(request.user))


@login_required
def change_password_view(request):
    """Allow any signed-in role to update their password safely."""
    form = StyledPasswordChangeForm(user=request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Your password has been updated.")
        return redirect(_dashboard_url_for(user))

    return render(request, "accounts/change_password.html", {"form": form})


@role_required(User.Role.ADMIN)
def admin_dashboard_view(request):
    """Admin (University) landing dashboard."""
    context = {
        "page_title": "Admin Dashboard",
        "role_badge": "Admin (University)",
        "stats": _academic_counts(),
        "subjects": Subject.objects.select_related("course", "course__department").all()[:8],
        "planned_modules": [
            ("Verify College & Course Requests", "Phase 4", "pending"),
            ("Manage Staff, Departments, Courses, Subjects & Syllabus", "Phase 4", "pending"),
            ("Manage Notifications", "Phase 4", "pending"),
            ("View Students & Timetable", "Phase 4", "pending"),
        ],
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.COLLEGE)
def college_dashboard_view(request):
    """College landing dashboard."""
    context = {
        "page_title": "College Dashboard",
        "role_badge": "College Portal",
        "stats": _academic_counts(),
        "subjects": Subject.objects.select_related("course", "course__department").all()[:8],
        "planned_modules": [
            ("Manage Profile", "Phase 5", "pending"),
            ("View Courses & Send Requests", "Phase 5", "pending"),
            ("Manage Students & Admissions", "Phase 5", "pending"),
            ("View Notifications", "Phase 5", "pending"),
        ],
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.STAFF)
def staff_dashboard_view(request):
    """Staff (University Staff) landing dashboard."""
    context = {
        "page_title": "Staff Dashboard",
        "role_badge": "University Staff",
        "stats": _academic_counts(),
        "subjects": Subject.objects.select_related("course", "course__department").all()[:8],
        "planned_modules": [
            ("View Profile", "Phase 6", "pending"),
            ("Manage Timetable", "Phase 6", "pending"),
            ("View Notifications", "Phase 6", "pending"),
            ("View Application Details", "Phase 6", "pending"),
        ],
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.STUDENT)
def student_dashboard_view(request):
    """Student landing dashboard (links to NLP question bank & generator)."""
    stats = _academic_counts()
    stats["question_count"] = Question.objects.count()
    stats["paper_count"] = GeneratedPaper.objects.count()
    context = {
        "page_title": "Student Dashboard",
        "role_badge": "Student Portal",
        "stats": stats,
        "show_question_actions": True,
        "subjects": Subject.objects.select_related("course", "course__department").all()[:8],
        "planned_modules": [
            ("Manage Old Question Using NLP", "Ready", "done"),
            ("Generate Question Paper & PDF Export", "Ready", "done"),
            ("Manage Profile, View Admission & Notifications", "Phase 6", "pending"),
            ("View Timetable & Syllabus", "Phase 6", "pending"),
        ],
    }
    return render(request, "accounts/dashboard.html", context)
