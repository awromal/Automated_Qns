"""Built-in, department-grouped Admin management views."""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from academics.models import Course, Department, Subject

from .admin_forms import (
    AdminUserCreateForm,
    AdminUserEditForm,
    CourseForm,
    DepartmentForm,
    SubjectForm,
)
from .decorators import role_required
from .models import User


def _parse_pos_int(raw: str) -> int | None:
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    val = int(raw)
    return val if val > 0 else None


@role_required(User.Role.ADMIN)
def manage_subjects_view(request):
    """Group subjects under Department -> Course with authority info & filter."""
    departments_all = Department.objects.select_related("head").order_by("name")
    dept_filter = request.GET.get("department", "").strip()
    dept_pk = _parse_pos_int(dept_filter)

    departments_qs = departments_all
    if dept_pk is not None:
        departments_qs = departments_qs.filter(pk=dept_pk)

    grouped_departments = []
    total_subjects = 0
    for dept in departments_qs:
        courses_list = []
        dept_subject_count = 0
        for course in dept.courses.order_by("code"):
            subjects = list(
                course.subjects.annotate(question_count=Count("questions")).order_by("semester", "code")
            )
            dept_subject_count += len(subjects)
            courses_list.append({"course": course, "subjects": subjects})
        total_subjects += dept_subject_count
        grouped_departments.append(
            {
                "department": dept,
                "courses": courses_list,
                "subject_count": dept_subject_count,
            }
        )

    return render(
        request,
        "accounts/admin/subjects_list.html",
        {
            "grouped_departments": grouped_departments,
            "departments_all": departments_all,
            "dept_filter": dept_filter,
            "total_subjects": total_subjects,
        },
    )


@role_required(User.Role.ADMIN)
def subject_create_view(request):
    initial = {}
    course_param = request.GET.get("course", "").strip()
    if course_param.isdigit():
        initial["course"] = int(course_param)
    form = SubjectForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        subj = form.save()
        messages.success(request, f"Added subject {subj.code} — {subj.name} under {subj.course.department.name}.")
        return redirect(f"{reverse('accounts:manage_subjects')}?department={subj.course.department_id}")
    return render(
        request,
        "accounts/admin/generic_form.html",
        {
            "form": form,
            "page_title": "Add Subject",
            "page_subtitle": "Assign the subject to its department course so it stays cleanly grouped.",
            "submit_label": "Save Subject",
            "back_url_name": "accounts:manage_subjects",
            "back_label": "Back to Subjects",
        },
    )


@role_required(User.Role.ADMIN)
def subject_edit_view(request, pk: int):
    subj = get_object_or_404(Subject.objects.select_related("course__department"), pk=pk)
    form = SubjectForm(request.POST or None, instance=subj)
    if request.method == "POST" and form.is_valid():
        subj = form.save()
        messages.success(request, f"Updated subject {subj.code}.")
        return redirect(f"{reverse('accounts:manage_subjects')}?department={subj.course.department_id}")
    return render(
        request,
        "accounts/admin/generic_form.html",
        {
            "form": form,
            "page_title": f"Edit {subj.code}",
            "page_subtitle": f"{subj.name} · {subj.course.department.name}",
            "submit_label": "Save Changes",
            "back_url_name": "accounts:manage_subjects",
            "back_label": "Back to Subjects",
        },
    )


@role_required(User.Role.ADMIN)
def subject_delete_view(request, pk: int):
    subj = get_object_or_404(Subject.objects.select_related("course__department"), pk=pk)
    if request.method == "POST":
        label = f"{subj.code} — {subj.name}"
        dept_id = subj.course.department_id
        subj.delete()
        messages.info(request, f"Deleted subject {label}.")
        return redirect(f"{reverse('accounts:manage_subjects')}?department={dept_id}")
    return render(
        request,
        "accounts/admin/confirm_delete.html",
        {
            "page_title": "Delete Subject",
            "item_name": f"{subj.code} — {subj.name}",
            "warning_text": "All syllabus units and questions linked to this subject will also be removed.",
            "back_url_name": "accounts:manage_subjects",
        },
    )


@role_required(User.Role.ADMIN)
def manage_users_view(request):
    """Group users by Department (plus University-Wide) with role & department filters."""
    departments_all = Department.objects.select_related("head").order_by("name")
    role_filter = request.GET.get("role", "").strip().upper()
    dept_filter = request.GET.get("department", "").strip()

    users_qs = User.objects.select_related("department", "reports_to").order_by("role", "username")
    if role_filter in dict(User.Role.choices):
        users_qs = users_qs.filter(role=role_filter)
    if dept_filter == "none":
        users_qs = users_qs.filter(department__isnull=True)
    else:
        dept_pk = _parse_pos_int(dept_filter)
        if dept_pk is not None:
            users_qs = users_qs.filter(department_id=dept_pk)

    # Build grouped list by department
    groups: list[dict] = []
    uni_users = [u for u in users_qs if u.department_id is None]
    if uni_users:
        groups.append(
            {
                "key": "none",
                "title": "University-Wide Leadership & Administration",
                "subtitle": "Users not tied to a single department (Admin, Vice Principal, Central College Office)",
                "head": None,
                "users": uni_users,
            }
        )

    dept_map: dict[int, list[User]] = {}
    for u in users_qs:
        if u.department_id is not None:
            dept_map.setdefault(u.department_id, []).append(u)

    for dept in departments_all:
        members = dept_map.get(dept.id, [])
        if members:
            groups.append(
                {
                    "key": str(dept.id),
                    "title": f"{dept.code} — {dept.name}" if dept.code else dept.name,
                    "subtitle": f"Department Authority: {dept.head.get_display_name()}" if dept.head else "No department authority assigned yet",
                    "head": dept.head,
                    "users": members,
                }
            )

    return render(
        request,
        "accounts/admin/users_list.html",
        {
            "groups": groups,
            "total_users": sum(len(g["users"]) for g in groups),
            "departments_all": departments_all,
            "role_filter": role_filter,
            "dept_filter": dept_filter,
            "role_choices": User.Role.choices,
        },
    )


@role_required(User.Role.ADMIN)
def user_create_view(request):
    initial = {}
    dept_param = request.GET.get("department", "").strip()
    if dept_param.isdigit():
        initial["department"] = int(dept_param)
    form = AdminUserCreateForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        dept_label = f" in {user.department.name}" if user.department else " (University-Wide)"
        messages.success(request, f"Created account for {user.username} ({user.get_role_display()}){dept_label}.")
        return redirect("accounts:manage_users")
    return render(
        request,
        "accounts/admin/generic_form.html",
        {
            "form": form,
            "page_title": "Add User",
            "page_subtitle": "Assign a role, department, designation (e.g., HOD, Secretary, Vice Principal), and reporting authority.",
            "submit_label": "Create Account",
            "back_url_name": "accounts:manage_users",
            "back_label": "Back to Users",
        },
    )


@role_required(User.Role.ADMIN)
def user_edit_view(request, pk: int):
    target_user = get_object_or_404(User.objects.select_related("department", "reports_to"), pk=pk)
    form = AdminUserEditForm(request.POST or None, instance=target_user)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        if updated.pk == request.user.pk:
            updated.is_active = True
            updated.role = User.Role.ADMIN
        updated.save()
        messages.success(request, f"Updated account for {target_user.username}.")
        return redirect("accounts:manage_users")
    return render(
        request,
        "accounts/admin/generic_form.html",
        {
            "form": form,
            "page_title": f"Edit {target_user.username}",
            "page_subtitle": f"Current role: {target_user.get_role_display()}",
            "submit_label": "Save Changes",
            "back_url_name": "accounts:manage_users",
            "back_label": "Back to Users",
        },
    )


@role_required(User.Role.ADMIN)
@require_POST
def user_toggle_active_view(request, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk:
        messages.warning(request, "You cannot deactivate your own account.")
        return redirect("accounts:manage_users")
    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=["is_active"])
    state = "activated" if target_user.is_active else "deactivated"
    messages.info(request, f"Account {target_user.username} {state}.")
    return redirect("accounts:manage_users")


@role_required(User.Role.ADMIN)
def manage_departments_view(request):
    """View & manage Departments (with code, authority/head, member counts) and Courses."""
    dept_form = DepartmentForm(prefix="dept")
    course_form = CourseForm(prefix="course")

    if request.method == "POST":
        if "submit_dept" in request.POST:
            dept_form = DepartmentForm(request.POST, prefix="dept")
            if dept_form.is_valid():
                d = dept_form.save()
                messages.success(request, f"Added department '{d.name}'.")
                return redirect("accounts:manage_departments")
        elif "submit_course" in request.POST:
            course_form = CourseForm(request.POST, prefix="course")
            if course_form.is_valid():
                c = course_form.save()
                messages.success(request, f"Added course {c.code} — {c.name} under {c.department.name}.")
                return redirect("accounts:manage_departments")

    departments = (
        Department.objects.select_related("head")
        .annotate(
            course_count=Count("courses", distinct=True),
            staff_count=Count("members", filter=Q(members__role=User.Role.STAFF), distinct=True),
            student_count=Count("members", filter=Q(members__role=User.Role.STUDENT), distinct=True),
            template_count=Count("paper_templates", distinct=True),
        )
        .order_by("name")
    )
    courses = (
        Course.objects.select_related("department")
        .annotate(subject_count=Count("subjects", distinct=True))
        .order_by("department__name", "code")
    )
    return render(
        request,
        "accounts/admin/departments_courses.html",
        {
            "departments": departments,
            "courses": courses,
            "dept_form": dept_form,
            "course_form": course_form,
        },
    )


@role_required(User.Role.ADMIN)
@require_POST
def department_delete_view(request, pk: int):
    dept = get_object_or_404(Department, pk=pk)
    name = dept.name
    dept.delete()
    messages.info(request, f"Deleted department '{name}'.")
    return redirect("accounts:manage_departments")


@role_required(User.Role.ADMIN)
@require_POST
def course_delete_view(request, pk: int):
    course = get_object_or_404(Course, pk=pk)
    label = f"{course.code} — {course.name}"
    course.delete()
    messages.info(request, f"Deleted course '{label}'.")
    return redirect("accounts:manage_departments")
