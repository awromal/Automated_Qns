"""Phase 2 unit tests for NLP utilities, PDF extraction, CRUD & analytics."""
from io import BytesIO, StringIO
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, Department, Subject
from accounts.models import User

from .forms import OldPaperUploadForm, PaperGeneratorForm
from .generator import SectionSpec, generate_question_paper
from .models import GeneratedPaper, OldQuestionPaper, Question
from .nlp_utils import (
    classify_difficulty,
    extract_questions_from_pdf,
    extract_questions_from_pdf_with_meta,
    find_similar_questions,
    split_text_into_questions,
)
from .pdf_export import build_question_paper_pdf


class NLPUtilsTests(TestCase):
    def test_classify_difficulty_verb_rules_and_priority(self):
        self.assertEqual(classify_difficulty("Define primary key in DBMS."), "EASY")
        self.assertEqual(classify_difficulty("Explain normalization with examples."), "MEDIUM")
        self.assertEqual(classify_difficulty("Design an ER diagram for a hospital."), "HARD")
        # Higher level verb wins when both appear
        self.assertEqual(
            classify_difficulty("Define 3NF and critically evaluate why BCNF is stronger."),
            "HARD",
        )
        # Word boundary: "statement" should not falsely trigger "state" (EASY)
        self.assertEqual(
            classify_difficulty("Write a SQL statement for joining tables."),
            "MEDIUM",
        )
        # Marks fallback when no verb matches
        self.assertEqual(classify_difficulty("Primary key vs foreign key.", marks=2), "EASY")
        self.assertEqual(classify_difficulty("Primary key vs foreign key.", marks=5), "MEDIUM")
        self.assertEqual(classify_difficulty("Database concurrency protocols.", marks=10), "HARD")

    def test_split_text_filters_headers_and_extracts_marks(self):
        sample_text = """
        University Examination 2024
        Time: 3 Hours
        Maximum Marks: 75
        PART A
        1. Define DBMS and state two advantages. [2 Marks]
        2. Explain normalization with suitable examples. (5 marks)
        3. Design an ER schema for a library system. [10]
        """
        parsed = split_text_into_questions(sample_text, default_marks=5)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["marks"], 2)
        self.assertEqual(parsed[1]["marks"], 5)
        self.assertEqual(parsed[2]["marks"], 10)
        self.assertEqual(parsed[2]["difficulty"], "HARD")

    def test_split_text_detects_section_marks_and_cleans_ocr_headers(self):
        sample_text = """
        II Semester B.C.A. (NEP) Degree Examination, October - 2022
        Instructions to Candidates:
        SECTION-A
        Answer any five questions. (5 × 2 = 10)
        1. Define Database and Database Management system.
        2. List data types allowed in SQL. 6。 What is concurrency control? SECTION-B
        Answer any four questions. (4 x 6 = 24)
        3. Explain the main characteristics of Database approach.
        """
        parsed = split_text_into_questions(sample_text, default_marks=8)
        self.assertEqual(len(parsed), 4)
        self.assertEqual(parsed[0]["marks"], 2)
        self.assertEqual(parsed[1]["marks"], 2)
        self.assertEqual(parsed[2]["marks"], 2)
        self.assertEqual(parsed[3]["marks"], 6)
        self.assertNotIn("SECTION-B", parsed[2]["question_text"])
        self.assertNotIn("Instructions to Candidates", parsed[0]["question_text"])

    def test_find_similar_questions_detects_duplicates_and_skips_unrelated(self):
        existing = [
            (1, "Explain 1NF, 2NF, and 3NF normalization with suitable examples."),
            (2, "List the sorting algorithms used in data structures."),
        ]
        near_dup = find_similar_questions(
            "Explain 1NF, 2NF, and 3NF normalization with suitable examples.",
            existing,
        )
        self.assertEqual(len(near_dup), 1)
        self.assertEqual(near_dup[0].question_id, 1)
        self.assertTrue(near_dup[0].is_near_duplicate)

        similar = find_similar_questions(
            "Explain 1NF, 2NF, and 3NF normalization using an example.",
            existing,
        )
        self.assertEqual(len(similar), 1)
        self.assertEqual(similar[0].question_id, 1)

        unrelated = find_similar_questions(
            "Design a Python class for student attendance tracking.",
            existing,
        )
        self.assertEqual(unrelated, [])

    @patch("qpaper.nlp_utils._extract_text_via_ocr", return_value="")
    @patch("pdfplumber.open")
    def test_extract_questions_from_scanned_empty_pdf_raises_value_error(self, mock_open, _mock_ocr):
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "   "
        mock_pdf.pages = [mock_page]
        mock_open.return_value.__enter__.return_value = mock_pdf

        with self.assertRaisesMessage(ValueError, "scanned or image-only"):
            extract_questions_from_pdf(BytesIO(b"%PDF-1.4 empty"))

    @patch(
        "qpaper.nlp_utils._extract_text_via_ocr",
        return_value=(
            "1. Define operating system and state its goals. [2 Marks]\n"
            "2. Analyze deadlock avoidance algorithms. [10 Marks]"
        ),
    )
    @patch("pdfplumber.open")
    def test_extract_questions_uses_ocr_fallback_for_scanned_pdf(self, mock_open, mock_ocr):
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = ""
        mock_pdf.pages = [mock_page]
        mock_open.return_value.__enter__.return_value = mock_pdf

        items, used_ocr = extract_questions_from_pdf_with_meta(BytesIO(b"%PDF-1.4 scanned"))
        self.assertTrue(used_ocr)
        self.assertTrue(mock_ocr.called)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["difficulty"], "EASY")
        self.assertEqual(items[1]["difficulty"], "HARD")

    @patch("pdfplumber.open")
    def test_extract_questions_from_valid_text_pdf(self, mock_open):
        mock_pdf = MagicMock()
        mock_page = MagicMock()
        mock_page.extract_text.return_value = (
            "1. Define relational algebra. [2 Marks]\n"
            "2. Analyze deadlock handling methods in DBMS. [10 Marks]"
        )
        mock_pdf.pages = [mock_page]
        mock_open.return_value.__enter__.return_value = mock_pdf

        items = extract_questions_from_pdf(BytesIO(b"%PDF-1.4 fake"))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["difficulty"], "EASY")
        self.assertEqual(items[1]["difficulty"], "HARD")


class QpaperViewsAndFormsTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="student_q", password="Password@123", role=User.Role.STUDENT
        )
        self.staff = User.objects.create_user(
            username="staff_q", password="Password@123", role=User.Role.STAFF
        )
        dept = Department.objects.create(name="CS")
        course = Course.objects.create(department=dept, name="BCA", code="BCA")
        self.subject = Subject.objects.create(
            course=course, name="Database Management Systems", code="BCA301", semester=3, total_units=5
        )

    def test_non_student_cannot_access_qpaper_pages(self):
        self.client.force_login(self.staff)
        for url_name in ("qpaper:bank", "qpaper:upload_paper", "qpaper:analytics"):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 403)

    def test_upload_form_rejects_non_pdf_and_fake_header(self):
        txt_file = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        form_txt = OldPaperUploadForm(
            data={"subject": self.subject.id, "exam_year": 2024, "default_marks": 5},
            files={"pdf_file": txt_file},
        )
        self.assertFalse(form_txt.is_valid())
        self.assertIn("pdf_file", form_txt.errors)

        fake_pdf = SimpleUploadedFile("fake.pdf", b"not a real pdf", content_type="application/pdf")
        form_fake = OldPaperUploadForm(
            data={"subject": self.subject.id, "exam_year": 2024, "default_marks": 5},
            files={"pdf_file": fake_pdf},
        )
        self.assertFalse(form_fake.is_valid())
        self.assertIn("pdf_file", form_fake.errors)

    def test_manual_add_duplicate_warning_and_increment(self):
        self.client.force_login(self.student)
        # First save
        resp1 = self.client.post(
            reverse("qpaper:question_add"),
            {
                "subject": self.subject.id,
                "unit_number": 4,
                "marks": 5,
                "difficulty": "MEDIUM",
                "frequency_count": 1,
                "question_text": "Explain 1NF, 2NF, and 3NF normalization with examples.",
                "auto_classify": "on",
            },
        )
        self.assertEqual(resp1.status_code, 302)
        q1 = Question.objects.get()
        self.assertEqual(q1.difficulty, "MEDIUM")

        # Similar question triggers warning instead of blind duplicate save
        resp2 = self.client.post(
            reverse("qpaper:question_add"),
            {
                "subject": self.subject.id,
                "unit_number": 4,
                "marks": 5,
                "difficulty": "MEDIUM",
                "frequency_count": 1,
                "question_text": "Explain 1NF, 2NF, and 3NF normalization using examples.",
                "auto_classify": "on",
            },
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Similar question(s) already exist")
        self.assertEqual(Question.objects.count(), 1)

        # Increment frequency count on existing question
        resp3 = self.client.post(reverse("qpaper:question_increment", args=[q1.id]))
        self.assertEqual(resp3.status_code, 302)
        q1.refresh_from_db()
        self.assertEqual(q1.frequency_count, 2)

    @patch("qpaper.views.extract_questions_from_pdf_with_meta")
    def test_pdf_upload_and_review_saves_and_merges(self, mock_extract):
        self.client.force_login(self.student)
        existing_q = Question.objects.create(
            subject=self.subject,
            unit_number=1,
            marks=2,
            difficulty="EASY",
            question_text="Define DBMS and list two advantages.",
        )
        mock_extract.return_value = (
            [
                {
                    "question_text": "Define DBMS and list two advantages.",
                    "marks": 2,
                    "difficulty": "EASY",
                    "keywords": "dbms, advantages",
                    "unit_number": 1,
                },
                {
                    "question_text": "Design an ER diagram for a hospital database.",
                    "marks": 10,
                    "difficulty": "HARD",
                    "keywords": "diagram, hospital, database",
                    "unit_number": 1,
                },
            ],
            False,
        )

        valid_pdf = SimpleUploadedFile(
            "dbms_2024.pdf",
            b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF",
            content_type="application/pdf",
        )
        upload_resp = self.client.post(
            reverse("qpaper:upload_paper"),
            {"subject": self.subject.id, "exam_year": 2024, "default_marks": 5, "pdf_file": valid_pdf},
        )
        self.assertRedirects(upload_resp, reverse("qpaper:review_extracted"))

        review_resp = self.client.post(
            reverse("qpaper:review_extracted"),
            {
                "action": "save",
                "include_0": "on",
                "text_0": "Define DBMS and list two advantages.",
                "unit_0": "1",
                "marks_0": "2",
                "difficulty_0": "EASY",
                "mode_0": "merge",
                "include_1": "on",
                "text_1": "Design an ER diagram for a hospital database.",
                "unit_1": "1",
                "marks_1": "10",
                "difficulty_1": "HARD",
                "mode_1": "save",
            },
        )
        self.assertEqual(review_resp.status_code, 302)
        existing_q.refresh_from_db()
        self.assertEqual(existing_q.frequency_count, 2)
        self.assertEqual(Question.objects.count(), 2)
        # Clean up uploaded test file
        for paper in OldQuestionPaper.objects.all():
            paper.pdf_file.delete(save=False)

    def test_paste_question_text_flow_saves_without_pdf_file(self):
        self.client.force_login(self.student)
        paste_resp = self.client.post(
            reverse("qpaper:upload_paper"),
            {
                "import_mode": "paste",
                "subject": self.subject.id,
                "default_marks": 5,
                "raw_text": (
                    "1. Define functional dependency. [2 Marks]\n"
                    "2. Explain normalization forms. [5 Marks]"
                ),
            },
        )
        self.assertRedirects(paste_resp, reverse("qpaper:review_extracted"))

        review_resp = self.client.post(
            reverse("qpaper:review_extracted"),
            {
                "action": "save",
                "include_0": "on",
                "text_0": "Define functional dependency.",
                "unit_0": "4",
                "marks_0": "2",
                "difficulty_0": "EASY",
                "mode_0": "save",
                "include_1": "on",
                "text_1": "Explain normalization forms.",
                "unit_1": "4",
                "marks_1": "5",
                "difficulty_1": "MEDIUM",
                "mode_1": "save",
            },
        )
        self.assertEqual(review_resp.status_code, 302)
        self.assertEqual(Question.objects.count(), 2)
        self.assertEqual(OldQuestionPaper.objects.count(), 0)

    def test_edit_delete_and_analytics_views(self):
        self.client.force_login(self.student)
        q = Question.objects.create(
            subject=self.subject,
            unit_number=2,
            marks=5,
            difficulty="MEDIUM",
            frequency_count=2,
            question_text="Compare relational algebra and relational calculus.",
        )
        edit_resp = self.client.post(
            reverse("qpaper:question_edit", args=[q.id]),
            {
                "subject": self.subject.id,
                "unit_number": 2,
                "marks": 5,
                "difficulty": "MEDIUM",
                "frequency_count": 3,
                "question_text": "Compare relational algebra and relational calculus with examples.",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)
        q.refresh_from_db()
        self.assertEqual(q.frequency_count, 3)

        analytics_resp = self.client.get(f"{reverse('qpaper:analytics')}?subject={self.subject.id}")
        self.assertEqual(analytics_resp.status_code, 200)
        self.assertContains(analytics_resp, "Relational")
        self.assertContains(analytics_resp, "3&times;")

        delete_resp = self.client.post(reverse("qpaper:question_delete", args=[q.id]))
        self.assertEqual(delete_resp.status_code, 302)
        self.assertEqual(Question.objects.count(), 0)

    def test_seed_phase2_is_idempotent(self):
        call_command("seed_phase2", stdout=StringIO())
        count_first = Question.objects.count()
        self.assertEqual(count_first, 20)
        call_command("seed_phase2", stdout=StringIO())
        self.assertEqual(Question.objects.count(), count_first)


class PaperGenerationAndPDFTests(TestCase):
    def setUp(self):
        call_command("seed_phase1", stdout=StringIO())
        call_command("seed_phase2", stdout=StringIO())
        self.student = User.objects.get(username="student_demo")
        self.staff = User.objects.get(username="staff_demo")
        self.subject = Subject.objects.get(code="BCA301")

    def test_generator_matches_sections_marks_and_no_duplicates(self):
        sections = [
            SectionSpec("Part A", 5, 2),
            SectionSpec("Part B", 5, 5),
            SectionSpec("Part C", 4, 10),
        ]
        paper = generate_question_paper(
            subject=self.subject,
            title="Midterm DBMS Test",
            sections=sections,
            duration_minutes=180,
            easy_pct=30,
            medium_pct=50,
            hard_pct=20,
            uploaded_pdf_only=False,
            generated_by=self.student,
            seed=42,
        )
        self.assertEqual(paper.total_marks, 75)
        entries = list(paper.paper_questions.select_related("question"))
        self.assertEqual(len(entries), 14)
        # No duplicate question IDs inside the same generated paper
        q_ids = [e.question_id for e in entries]
        self.assertEqual(len(q_ids), len(set(q_ids)))
        # Ensure strong unit coverage across the 5 seeded units
        units_used = {e.question.unit_number for e in entries}
        self.assertGreaterEqual(len(units_used), 4)

    def test_generator_warns_when_pool_is_too_small(self):
        tiny_subject = Subject.objects.get(code="BCA302")
        Question.objects.create(
            subject=tiny_subject,
            unit_number=1,
            marks=5,
            difficulty="EASY",
            question_text="Define an array in data structures.",
        )
        paper = generate_question_paper(
            subject=tiny_subject,
            title="Small Bank Test",
            sections=[SectionSpec("Part A", 3, 5)],
            easy_pct=0,
            medium_pct=100,
            hard_pct=0,
            uploaded_pdf_only=False,
            seed=1,
        )
        self.assertEqual(paper.total_marks, 5)
        self.assertTrue(paper.warning_list())

    def test_generator_form_rejects_bad_difficulty_sum(self):
        form = PaperGeneratorForm(
            data={
                "subject": self.subject.id,
                "title": "Bad Split Paper",
                "duration_minutes": 180,
                "part_a_count": 2,
                "part_a_marks": 5,
                "part_b_count": 0,
                "part_b_marks": 5,
                "part_c_count": 0,
                "part_c_marks": 10,
                "easy_pct": 50,
                "medium_pct": 50,
                "hard_pct": 20,
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("100%", str(form.non_field_errors()))

    def test_pdf_export_valid_and_escapes_xml_characters(self):
        Question.objects.create(
            subject=self.subject,
            unit_number=3,
            marks=2,
            difficulty="EASY",
            question_text="Compare operators <, >, and & in SQL & Python.",
        )
        paper = generate_question_paper(
            subject=self.subject,
            title="Special Chars <Test & Check>",
            sections=[SectionSpec("Part A", 5, 2)],
            uploaded_pdf_only=False,
            seed=7,
        )
        pdf_bytes = build_question_paper_pdf(paper)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_generate_preview_regenerate_pdf_and_delete_views(self):
        self.client.force_login(self.student)
        gen_resp = self.client.post(
            reverse("qpaper:generate_paper"),
            {
                "subject": self.subject.id,
                "title": "BCA End Sem Exam",
                "duration_minutes": 180,
                "part_a_count": 3,
                "part_a_marks": 2,
                "part_b_count": 3,
                "part_b_marks": 5,
                "part_c_count": 2,
                "part_c_marks": 10,
                "easy_pct": 30,
                "medium_pct": 50,
                "hard_pct": 20,
                "avoid_last_paper": "on",
            },
        )
        self.assertEqual(gen_resp.status_code, 302)
        paper = GeneratedPaper.objects.get()
        self.assertEqual(paper.total_marks, 41)

        preview_resp = self.client.get(reverse("qpaper:paper_preview", args=[paper.pk]))
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, "BCA End Sem Exam")

        pdf_resp = self.client.get(reverse("qpaper:paper_pdf", args=[paper.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF-"))

        regen_resp = self.client.post(reverse("qpaper:paper_regenerate", args=[paper.pk]))
        self.assertEqual(regen_resp.status_code, 302)
        self.assertEqual(GeneratedPaper.objects.count(), 2)

        del_resp = self.client.post(reverse("qpaper:paper_delete", args=[paper.pk]))
        self.assertRedirects(del_resp, reverse("qpaper:paper_list"))
        self.assertEqual(GeneratedPaper.objects.count(), 1)

        # Role guard check
        self.client.force_login(self.staff)
        forbidden = self.client.get(reverse("qpaper:generate_paper"))
        self.assertEqual(forbidden.status_code, 403)

    def test_generator_uploaded_pdf_only_excludes_seeded_questions(self):
        pdf = OldQuestionPaper.objects.create(
            subject=self.subject,
            exam_year=2024,
            pdf_file="old_papers/sample_2024.pdf",
            uploaded_by=self.student,
        )
        pdf_q1 = Question.objects.create(
            old_paper=pdf,
            subject=self.subject,
            unit_number=1,
            marks=8,
            difficulty="EASY",
            question_text="Define relational schema from uploaded PDF.",
        )
        pdf_q2 = Question.objects.create(
            old_paper=pdf,
            subject=self.subject,
            unit_number=2,
            marks=8,
            difficulty="MEDIUM",
            question_text="Explain SQL joins from uploaded PDF.",
        )

        # Default uploaded_pdf_only=True ignores seeded 2/5/10-mark questions
        paper = generate_question_paper(
            subject=self.subject,
            title="PDF Only Paper",
            sections=[SectionSpec("Part A", 2, 8)],
            seed=1,
        )
        picked_ids = set(paper.paper_questions.values_list("question_id", flat=True))
        self.assertEqual(picked_ids, {pdf_q1.id, pdf_q2.id})

        # Asking for seeded-only marks (2M) fails cleanly when uploaded_pdf_only=True
        with self.assertRaisesMessage(ValueError, "Could not match any questions"):
            generate_question_paper(
                subject=self.subject,
                title="Should Ignore Seeded",
                sections=[SectionSpec("Part A", 2, 2)],
                uploaded_pdf_only=True,
                seed=1,
            )
