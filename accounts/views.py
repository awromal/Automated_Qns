"""Authentication and role dashboard views for Phase 1."""
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from academics.models import Course, Department, Subject, Syllabus
from qpaper.models import GeneratedPaper, OldQuestionPaper, PaperTemplate, Question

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
    """Admin (University) landing dashboard with full in-app management."""
    stats = _academic_counts()
    stats["template_count"] = PaperTemplate.objects.count()
    stats["user_count"] = User.objects.count()
    stats["paper_count"] = GeneratedPaper.objects.count()
    stats["question_count"] = Question.objects.count()
    context = {
        "page_title": "Admin Dashboard",
        "role_badge": "Admin",
        "is_admin_dashboard": True,
        "stats": stats,
        "subjects": Subject.objects.select_related("course", "course__department").all()[:8],
        "recent_templates": PaperTemplate.objects.order_by("-created_at")[:5],
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.COLLEGE)
def college_dashboard_view(request):
    """College landing dashboard scoped to user's department when assigned."""
    from qpaper.views import _scoped_papers, _scoped_subjects, _scoped_templates

    subjects = list(_scoped_subjects(request.user)[:8])
    context = {
        "page_title": "College Dashboard",
        "role_badge": "College Portal",
        "stats": {
            "department_count": 1 if request.user.department_id else Department.objects.count(),
            "course_count": Course.objects.filter(department_id=request.user.department_id).count()
            if request.user.department_id
            else Course.objects.count(),
            "subject_count": _scoped_subjects(request.user).count(),
            "syllabus_count": Syllabus.objects.filter(subject__in=_scoped_subjects(request.user)).count(),
            "template_count": _scoped_templates(request.user).count(),
            "paper_count": _scoped_papers(request.user).count(),
        },
        "subjects": subjects,
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.STAFF)
def staff_dashboard_view(request):
    """Staff (University Staff / HOD) landing dashboard scoped to their department."""
    from qpaper.views import _scoped_papers, _scoped_subjects, _scoped_templates

    subjects = list(_scoped_subjects(request.user)[:8])
    context = {
        "page_title": "Staff Dashboard",
        "role_badge": request.user.designation or "Department Staff",
        "stats": {
            "department_count": 1 if request.user.department_id else 0,
            "course_count": Course.objects.filter(department_id=request.user.department_id).count()
            if request.user.department_id
            else 0,
            "subject_count": _scoped_subjects(request.user).count(),
            "syllabus_count": Syllabus.objects.filter(subject__in=_scoped_subjects(request.user)).count(),
            "template_count": _scoped_templates(request.user).count(),
            "paper_count": _scoped_papers(request.user).count(),
        },
        "subjects": subjects,
    }
    return render(request, "accounts/dashboard.html", context)


@role_required(User.Role.STUDENT)
def student_dashboard_view(request):
    """Student landing dashboard strictly scoped to their department & own papers."""
    from qpaper.views import _scoped_papers, _scoped_subjects, _scoped_templates

    subjects_qs = _scoped_subjects(request.user)
    own_papers_qs = _scoped_papers(request.user)
    dept_questions_qs = Question.objects.filter(subject__in=subjects_qs)

    stats = {
        "question_count": dept_questions_qs.count(),
        "subject_count": subjects_qs.count(),
        "pdf_count": OldQuestionPaper.objects.filter(subject__in=subjects_qs).count(),
        "paper_count": own_papers_qs.count(),
    }

    tile_styles = [
        ("teal", "database"),
        ("coral", "cpu"),
        ("blue", "code-2"),
        ("rose", "book-open"),
    ]
    subject_cards = []
    for idx, subj in enumerate(subjects_qs):
        q_count = dept_questions_qs.filter(subject=subj).count()
        pdf_q_count = dept_questions_qs.filter(subject=subj, old_paper__isnull=False).count()
        readiness = min(100, round((q_count / 25) * 100)) if q_count else 0
        color, icon = tile_styles[idx % len(tile_styles)]
        subject_cards.append(
            {
                "subject": subj,
                "q_count": q_count,
                "pdf_q_count": pdf_q_count,
                "readiness": readiness,
                "color": color,
                "icon": icon,
            }
        )

    recent_questions = list(dept_questions_qs.select_related("subject").order_by("-created_at", "-id")[:4])
    recent_papers = list(own_papers_qs.order_by("-generated_at")[:4])
    active_templates = list(_scoped_templates(request.user, active_only=True)[:4])

    context = {
        "page_title": "Dashboard",
        "role_badge": "Student",
        "stats": stats,
        "show_question_actions": True,
        "subject_cards": subject_cards,
        "recent_questions": recent_questions,
        "recent_papers": recent_papers,
        "active_templates": active_templates,
        "subjects": list(subjects_qs[:8]),
    }
    return render(request, "accounts/dashboard.html", context)
