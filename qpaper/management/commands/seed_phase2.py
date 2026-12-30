"""Idempotent management command to seed sample BCA301 DBMS historical questions."""
from django.core.management.base import BaseCommand

from academics.models import Subject
from qpaper.models import Question
from qpaper.nlp_utils import classify_difficulty, extract_keywords, find_similar_questions

SAMPLE_DBMS_QUESTIONS = [
    # Unit 1 — Introduction to DBMS
    (1, 2, "Define DBMS and list two advantages over file processing systems."),
    (1, 2, "State the meaning of data independence."),
    (1, 5, "Explain the three-schema architecture of a DBMS with a neat diagram."),
    (1, 10, "Design an ER diagram for a university library system and convert it to tables."),
    # Unit 2 — Relational Model & Algebra
    (2, 2, "What is a primary key and how does it differ from a candidate key?"),
    (2, 5, "Compare relational algebra and relational calculus with examples."),
    (2, 5, "Explain referential integrity constraints with suitable examples."),
    (2, 10, "Analyze the relational algebra operations selection, projection, and join on a student database."),
    # Unit 3 — SQL & Queries
    (3, 2, "List the main DDL and DML commands in SQL."),
    (3, 5, "Discuss the different types of SQL joins with examples."),
    (3, 5, "Write a short note on SQL views and triggers."),
    (3, 10, "Design SQL queries using nested subqueries, GROUP BY, and HAVING for an employee schema."),
    # Unit 4 — Normalization
    (4, 2, "Define functional dependency."),
    (4, 5, "Explain 1NF, 2NF, and 3NF normalization with suitable examples."),
    (4, 10, "Evaluate why BCNF is stronger than 3NF and derive a lossless decomposition example."),
    # Unit 5 — Transactions & Recovery
    (5, 2, "Mention the ACID properties of a transaction."),
    (5, 5, "Explain concurrency control and two-phase locking protocol."),
    (5, 10, "Analyze deadlock prevention and recovery techniques in database transactions."),
    # Intentionally repeated/similar question to showcase TF-IDF similarity
    (4, 5, "Explain 1NF, 2NF, and 3NF normalization using an example."),
    (1, 5, "Describe the three-schema DBMS architecture with a diagram."),
]


class Command(BaseCommand):
    help = "Seed sample BCA301 DBMS historical questions for Phase 2 & 3 testing."

    def handle(self, *args, **options):
        subject = Subject.objects.filter(code="BCA301").first()
        if not subject:
            self.stderr.write(
                self.style.ERROR("Subject BCA301 not found. Run 'python manage.py seed_phase1' first.")
            )
            return

        if Question.objects.filter(subject=subject).exists():
            self.stdout.write(
                self.style.WARNING("BCA301 already has questions; skipping sample question seed.")
            )
            return

        existing_pairs = []
        created = 0
        flagged = 0
        for unit, marks, text in SAMPLE_DBMS_QUESTIONS:
            matches = find_similar_questions(text, existing_pairs, limit=1)
            best = matches[0] if matches else None
            if best:
                # Bump frequency on original so analytics highlights repeated topics too
                orig = Question.objects.get(pk=best.question_id)
                orig.frequency_count += 1
                orig.save(update_fields=["frequency_count"])
                flagged += 1

            q = Question.objects.create(
                subject=subject,
                unit_number=unit,
                marks=marks,
                question_text=text,
                difficulty=classify_difficulty(text, marks=marks),
                frequency_count=1,
                detected_keywords=", ".join(extract_keywords(text)),
                is_similar_flag=bool(best),
                similar_to_id=best.question_id if best else None,
            )
            existing_pairs.append((q.id, q.question_text))
            created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {created} DBMS questions ({flagged} flagged as similar/repeated)."
            )
        )
