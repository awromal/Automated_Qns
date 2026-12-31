from django.urls import path

from . import admin_views, views

app_name = "accounts"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("change-password/", views.change_password_view, name="change_password"),
    path("dashboard/", views.dashboard_redirect_view, name="dashboard"),
    path("dashboard/admin/", views.admin_dashboard_view, name="admin_dashboard"),
    path("dashboard/college/", views.college_dashboard_view, name="college_dashboard"),
    path("dashboard/staff/", views.staff_dashboard_view, name="staff_dashboard"),
    path("dashboard/student/", views.student_dashboard_view, name="student_dashboard"),
    # Built-in Admin Management UI
    path("manage/subjects/", admin_views.manage_subjects_view, name="manage_subjects"),
    path("manage/subjects/add/", admin_views.subject_create_view, name="subject_add"),
    path("manage/subjects/<int:pk>/edit/", admin_views.subject_edit_view, name="subject_edit"),
    path("manage/subjects/<int:pk>/delete/", admin_views.subject_delete_view, name="subject_delete"),
    path("manage/users/", admin_views.manage_users_view, name="manage_users"),
    path("manage/users/add/", admin_views.user_create_view, name="user_add"),
    path("manage/users/<int:pk>/edit/", admin_views.user_edit_view, name="user_edit"),
    path("manage/users/<int:pk>/toggle/", admin_views.user_toggle_active_view, name="user_toggle"),
    path("manage/departments/", admin_views.manage_departments_view, name="manage_departments"),
    path("manage/departments/<int:pk>/delete/", admin_views.department_delete_view, name="department_delete"),
    path("manage/courses/<int:pk>/delete/", admin_views.course_delete_view, name="course_delete"),
]
