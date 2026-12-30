"""Idempotent management command to seed Phase 1 sample data and demo accounts."""
from django.core.management.base import BaseCommand

from academics.models import Course, Department, Subject, Syllabus
from accounts.models import User


DEMO_USERS = [
    ("admin", "Admin@1234", User.Role.ADMIN, "University", "Admin", "admin@university.edu", True),
    ("college_demo", "College@1234", User.Role.COLLEGE, "Demo", "College", "college@university.edu", False),
    ("staff_demo", "Staff@1234", User.Role.STAFF, "Faculty", "Staff", "staff@university.edu", False),
    ("student_demo", "Student@1234", User.Role.STUDENT, "BCA", "Student", "student@university.edu", False),
]

SAMPLE_SUBJECTS = [
    (
        "BCA301",
        "Database Management Systems",
        3,
        [
            (1, "Introduction to DBMS", "Database concepts, DBMS architecture, data independence, ER model, schemas."),
            (2, "Relational Model & Algebra", "Keys, integrity constraints, relational algebra, relational calculus."),
            (3, "SQL & Queries", "DDL, DML, joins, subqueries, aggregate functions, views, triggers."),
            (4, "Normalization", "Functional dependencies, 1NF, 2NF, 3NF, BCNF, decomposition."),
            (5, "Transactions & Recovery", "ACID properties, concurrency control, locking, deadlocks, backup and recovery."),
        ],
    ),
    (
        "BCA302",
        "Data Structures",
        3,
        [
            (1, "Arrays & Linked Lists", "Time complexity, arrays, singly linked list, doubly linked list, circular list."),
            (2, "Stacks & Queues", "Stack operations, infix to postfix, queues, circular queue, priority queue."),
            (3, "Trees", "Binary trees, BST, tree traversals, AVL trees, heap structures."),
            (4, "Graphs", "Graph representations, BFS, DFS, minimum spanning tree, shortest path."),
            (5, "Sorting & Searching", "Linear search, binary search, bubble, insertion, merge, quick sort, hashing."),
        ],
    ),
    (
        "BCA303",
        "Python Programming",
        3,
        [
            (1, "Python Basics", "Variables, data types, operators, control flow, loops."),
            (2, "Functions & Modules", "User-defined functions, recursion, lambda, modules, packages."),
            (3, "Data Collections", "Lists, tuples, sets, dictionaries, comprehensions, strings."),
            (4, "Object-Oriented Python", "Classes, objects, inheritance, polymorphism, encapsulation, exceptions."),
            (5, "Files & Libraries", "File handling, CSV, JSON, regular expressions, intro to NLP libraries."),
        ],
    ),
]


class Command(BaseCommand):
    help = "Seed Phase 1 sample academic data and demo accounts for all 4 roles."

    def handle(self, *args, **options):
        created_users = 0
        for username, password, role, first_name, last_name, email, is_superuser in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role,
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "is_staff": is_superuser,
                    "is_superuser": is_superuser,
                },
            )
            if created:
                user.set_password(password)
                user.save()
                created_users += 1

        dept, _ = Department.objects.get_or_create(
            name="Computer Science",
            defaults={"description": "Department of Computer Science and Applications."},
        )
        course, _ = Course.objects.get_or_create(
            code="BCA",
            defaults={
                "department": dept,
                "name": "Bachelor of Computer Applications",
                "duration_years": 3,
                "total_semesters": 6,
            },
        )

        created_subjects = 0
        created_units = 0
        for code, name, semester, units in SAMPLE_SUBJECTS:
            subject, subj_created = Subject.objects.get_or_create(
                code=code,
                defaults={
                    "course": course,
                    "name": name,
                    "semester": semester,
                    "total_units": len(units),
                },
            )
            if subj_created:
                created_subjects += 1
            for unit_number, unit_title, topics_text in units:
                _, unit_created = Syllabus.objects.get_or_create(
                    subject=subject,
                    unit_number=unit_number,
                    defaults={
                        "unit_title": unit_title,
                        "topics_text": topics_text,
                    },
                )
                if unit_created:
                    created_units += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: {created_users} new user(s), "
                f"{created_subjects} new subject(s), {created_units} new syllabus unit(s)."
            )
        )
