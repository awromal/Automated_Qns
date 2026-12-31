"""Seed reusable exam paper templates (idempotent)."""
from django.core.management.base import BaseCommand

from accounts.models import User
from qpaper.models import PaperTemplate

DEFAULT_TEMPLATES = [
    {
        "name": "Semester End Examination (75 Marks)",
        "exam_type": PaperTemplate.ExamType.SEMESTER,
        "description": "Standard 3-hour university end-semester question paper pattern.",
        "duration_minutes": 180,
        "part_a_count": 5,
        "part_a_marks": 2,
        "part_b_count": 5,
        "part_b_marks": 5,
        "part_c_count": 4,
        "part_c_marks": 10,
        "easy_pct": 30,
        "medium_pct": 50,
        "hard_pct": 20,
    },
    {
        "name": "Internal Assessment / Mid-Sem (30 Marks)",
        "exam_type": PaperTemplate.ExamType.INTERNAL,
        "description": "90-minute internal or mid-semester exam pattern.",
        "duration_minutes": 90,
        "part_a_count": 5,
        "part_a_marks": 2,
        "part_b_count": 2,
        "part_b_marks": 5,
        "part_c_count": 1,
        "part_c_marks": 10,
        "easy_pct": 40,
        "medium_pct": 40,
        "hard_pct": 20,
    },
    {
        "name": "Unit Test / Quick Revision (20 Marks)",
        "exam_type": PaperTemplate.ExamType.QUIZ,
        "description": "Short 45-minute unit test with Part A & B only.",
        "duration_minutes": 45,
        "part_a_count": 5,
        "part_a_marks": 2,
        "part_b_count": 2,
        "part_b_marks": 5,
        "part_c_count": 0,
        "part_c_marks": 10,
        "easy_pct": 50,
        "medium_pct": 40,
        "hard_pct": 10,
    },
]


class Command(BaseCommand):
    help = "Seed default reusable exam paper templates (safe to re-run)."

    def handle(self, *args, **options):
        creator = (
            User.objects.filter(role=User.Role.ADMIN).first()
            or User.objects.filter(role=User.Role.STAFF).first()
        )
        created_count = 0
        for data in DEFAULT_TEMPLATES:
            _, created = PaperTemplate.objects.get_or_create(
                name=data["name"],
                department=None,
                subject=None,
                defaults={**data, "created_by": creator, "is_active": True},
            )
            if created:
                created_count += 1
        self.stdout.write(
            self.style.SUCCESS(f"Seeded {created_count} new exam paper template(s).")
        )
