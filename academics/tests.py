"""Phase 1 unit tests for core academic models and seed command."""
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase

from accounts.models import User

from .models import Course, Department, Subject, Syllabus


class AcademicModelsTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name="Mathematics")
        self.course = Course.objects.create(
            department=self.dept,
            name="Bachelor of Science",
            code="BSCMATH",
        )
        self.subject = Subject.objects.create(
            course=self.course,
            name="Discrete Mathematics",
            code="MAT101",
            semester=1,
            total_units=5,
        )

    def test_string_representations(self):
        unit = Syllabus.objects.create(
            subject=self.subject,
            unit_number=1,
            unit_title="Set Theory",
            topics_text="Sets, subsets, relations, functions.",
        )
        self.assertEqual(str(self.dept), "Mathematics")
        self.assertIn("BSCMATH", str(self.course))
        self.assertIn("MAT101", str(self.subject))
        self.assertIn("Unit 1", str(unit))

    def test_unique_subject_unit_constraint(self):
        Syllabus.objects.create(
            subject=self.subject,
            unit_number=1,
            unit_title="Set Theory",
            topics_text="Sets and relations.",
        )
        with self.assertRaises(IntegrityError):
            Syllabus.objects.create(
                subject=self.subject,
                unit_number=1,
                unit_title="Duplicate Unit",
                topics_text="Should fail.",
            )

    def test_seed_phase1_is_idempotent(self):
        call_command("seed_phase1", stdout=StringIO())
        first_users = User.objects.count()
        first_subjects = Subject.objects.count()
        first_units = Syllabus.objects.count()

        call_command("seed_phase1", stdout=StringIO())
        self.assertEqual(User.objects.count(), first_users)
        self.assertEqual(Subject.objects.count(), first_subjects)
        self.assertEqual(Syllabus.objects.count(), first_units)
        self.assertGreaterEqual(first_subjects, 3)
        self.assertGreaterEqual(first_units, 15)
