from django.urls import path

from . import views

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
]
