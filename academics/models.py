"""Core Phase 1 academic models required as foreign keys for the question bank."""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Department(models.Model):
    """University academic department with optional code and authority/head."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(
        max_length=16,
        blank=True,
        help_text="Short department code (e.g., CS, ECE, MECH).",
    )
    head = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments",
        help_text="Designated authority / Head of Department responsible for this department.",
    )
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}" if self.code else self.name


class Course(models.Model):
    """Degree program offered under a department (e.g., BCA)."""

    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name="courses",
    )
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    duration_years = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1)],
    )
    total_semesters = models.PositiveSmallIntegerField(
        default=6,
        validators=[MinValueValidator(1)],
    )

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Subject(models.Model):
    """Subject taught within a course and semester."""

    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="subjects",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=24, unique=True)
    semester = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    total_units = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1)],
    )

    class Meta:
        ordering = ["course", "semester", "code"]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Syllabus(models.Model):
    """Unit-wise syllabus entry linked to a subject."""

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="syllabus_units",
    )
    unit_number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    unit_title = models.CharField(max_length=200)
    topics_text = models.TextField(help_text="Topics covered in this unit.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "unit_number"]
        verbose_name_plural = "Syllabus units"
        constraints = [
            models.UniqueConstraint(
                fields=["subject", "unit_number"],
                name="unique_subject_unit_number",
            )
        ]

    def __str__(self) -> str:
        return f"{self.subject.code} Unit {self.unit_number}: {self.unit_title}"
