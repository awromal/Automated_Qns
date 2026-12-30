"""Phase 2 models for historical question papers and categorized question bank."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from academics.models import Subject


class OldQuestionPaper(models.Model):
    """Uploaded previous year question paper PDF."""

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="old_papers",
    )
    exam_year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1990), MaxValueValidator(2100)],
        help_text="Year the exam was conducted (e.g., 2024).",
    )
    pdf_file = models.FileField(upload_to="old_papers/")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_old_papers",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-exam_year", "-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.subject.code} — {self.exam_year} Paper"


class Question(models.Model):
    """Single historical question categorized by subject, unit, marks, and difficulty."""

    class Difficulty(models.TextChoices):
        EASY = "EASY", "Easy"
        MEDIUM = "MEDIUM", "Medium"
        HARD = "HARD", "Hard"

    old_paper = models.ForeignKey(
        OldQuestionPaper,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="questions",
        help_text="Optional source PDF (blank when entered manually).",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    unit_number = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    marks = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    question_text = models.TextField()
    difficulty = models.CharField(
        max_length=10,
        choices=Difficulty.choices,
        default=Difficulty.MEDIUM,
    )
    frequency_count = models.PositiveIntegerField(
        default=1,
        help_text="How many times this question or a near-duplicate has appeared.",
    )
    detected_keywords = models.CharField(max_length=255, blank=True)
    is_similar_flag = models.BooleanField(default=False)
    similar_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="similar_variants",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject", "unit_number", "marks", "id"]

    def __str__(self) -> str:
        preview = self.question_text[:60] + ("..." if len(self.question_text) > 60 else "")
        return f"[{self.subject.code} U{self.unit_number} | {self.marks}M | {self.difficulty}] {preview}"


class GeneratedPaper(models.Model):
    """Saved snapshot of an automatically generated exam question paper."""

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="generated_papers",
    )
    title = models.CharField(max_length=200)
    exam_date = models.DateField(null=True, blank=True)
    total_marks = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    duration_minutes = models.PositiveSmallIntegerField(
        default=180,
        validators=[MinValueValidator(15), MaxValueValidator(600)],
    )
    easy_pct = models.PositiveSmallIntegerField(
        default=30,
        validators=[MaxValueValidator(100)],
    )
    medium_pct = models.PositiveSmallIntegerField(
        default=50,
        validators=[MaxValueValidator(100)],
    )
    hard_pct = models.PositiveSmallIntegerField(
        default=20,
        validators=[MaxValueValidator(100)],
    )
    warnings_text = models.TextField(
        blank=True,
        help_text="Newline-separated fallback notices recorded during generation.",
    )
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="generated_papers",
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-generated_at"]

    def warning_list(self) -> list[str]:
        return [line for line in self.warnings_text.splitlines() if line.strip()]

    def __str__(self) -> str:
        return f"{self.title} ({self.subject.code} — {self.total_marks}M)"


class GeneratedPaperQuestion(models.Model):
    """Ordered question entry belonging to a generated question paper."""

    generated_paper = models.ForeignKey(
        GeneratedPaper,
        on_delete=models.CASCADE,
        related_name="paper_questions",
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="appearances",
    )
    section_name = models.CharField(max_length=50)
    question_order = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    marks = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["question_order"]

    def __str__(self) -> str:
        return f"{self.section_name} Q{self.question_order} ({self.marks}M)"
