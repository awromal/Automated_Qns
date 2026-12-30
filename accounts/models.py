"""Custom User model with explicit university roles."""
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Application user account shared by all four PDF roles."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin (University)"
        COLLEGE = "COLLEGE", "College"
        STAFF = "STAFF", "Staff (University Staff)"
        STUDENT = "STUDENT", "Student"

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.STUDENT,
        help_text="Determines which portal and actions the user can access.",
    )
    phone = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["username"]

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN

    @property
    def is_college_role(self) -> bool:
        return self.role == self.Role.COLLEGE

    @property
    def is_staff_role(self) -> bool:
        return self.role == self.Role.STAFF

    @property
    def is_student_role(self) -> bool:
        return self.role == self.Role.STUDENT

    def get_display_name(self) -> str:
        full_name = self.get_full_name().strip()
        return full_name or self.username

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"
