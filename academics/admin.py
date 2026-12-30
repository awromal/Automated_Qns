from django.contrib import admin

from .models import Course, Department, Subject, Syllabus


class SyllabusInline(admin.TabularInline):
    model = Syllabus
    extra = 1
    fields = ("unit_number", "unit_title", "topics_text")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "duration_years", "total_semesters")
    list_filter = ("department",)
    search_fields = ("code", "name")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "course", "semester", "total_units")
    list_filter = ("course", "semester")
    search_fields = ("code", "name")
    inlines = [SyllabusInline]


@admin.register(Syllabus)
class SyllabusAdmin(admin.ModelAdmin):
    list_display = ("subject", "unit_number", "unit_title", "updated_at")
    list_filter = ("subject",)
    search_fields = ("unit_title", "topics_text")
