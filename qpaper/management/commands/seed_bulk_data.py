"""Idempotent bulk seed command to populate realistic multi-department university data.

Usage:
    python manage.py seed_bulk_data
    python manage.py seed_bulk_data --reset   # optional: clear generated bulk papers first
"""
from __future__ import annotations

import random

from django.core.management.base import BaseCommand
from django.db import transaction

from academics.models import Course, Department, Subject, Syllabus
from accounts.models import User
from qpaper.models import GeneratedPaper, GeneratedPaperQuestion, PaperTemplate, Question
from qpaper.nlp_utils import extract_keywords

DEPARTMENTS_DATA = [
    {
        "code": "CS",
        "name": "Computer Science",
        "description": "Computing, software engineering, data science, and AI programs.",
        "hod": ("hod_cs", "Dr. Aarav", "Menon"),
        "faculty": [("prof_cs1", "Priya", "Nair", "Senior Faculty"), ("prof_cs2", "Rohan", "Kulkarni", "Assistant Professor")],
        "secretary": ("sec_cs", "Meera", "Iyer"),
        "students": [("stu_cs1", "Ananya", "Sharma"), ("stu_cs2", "Kabir", "Verma"), ("stu_cs3", "Divya", "Rao")],
        "courses": [
            ("BCA", "Bachelor of Computer Applications", 3, 6, [
                ("BCA301", "Database Management Systems", 3),
                ("BCA302", "Data Structures", 3),
                ("BCA303", "Python Programming", 3),
                ("BCA401", "Operating Systems", 4),
            ]),
            ("MCA", "Master of Computer Applications", 2, 4, [
                ("MCA101", "Advanced Algorithms", 1),
                ("MCA102", "Machine Learning Foundations", 1),
            ]),
        ],
        "topics": [
            ("normalization", "relational database", "ACID properties"),
            ("binary trees", "graph traversal", "time complexity"),
            ("SQL indexing", "transaction isolation", "deadlock detection"),
            ("object-oriented design", "exception handling", "memory management"),
            ("process scheduling", "virtual memory", "paging algorithms"),
        ],
    },
    {
        "code": "ECE",
        "name": "Electronics & Communication",
        "description": "Circuits, embedded systems, signal processing, and telecommunications.",
        "hod": ("hod_ece", "Dr. Kavita", "Deshmukh"),
        "faculty": [("prof_ece1", "Suresh", "Pillai", "Senior Faculty"), ("prof_ece2", "Neha", "Joshi", "Assistant Professor")],
        "secretary": ("sec_ece", "Lakshmi", "Krishnan"),
        "students": [("stu_ece1", "Arjun", "Patel"), ("stu_ece2", "Sneha", "Reddy")],
        "courses": [
            ("BECE", "B.Tech Electronics & Communication", 4, 8, [
                ("ECE201", "Digital Electronics", 2),
                ("ECE301", "Signals and Systems", 3),
                ("ECE401", "Microprocessors & Interfacing", 4),
            ]),
            ("MECE", "M.Tech VLSI & Embedded Systems", 2, 4, [
                ("MECE101", "CMOS Analog Design", 1),
            ]),
        ],
        "topics": [
            ("Boolean algebra", "Karnaugh map", "flip-flops"),
            ("Fourier transform", "Laplace transform", "sampling theorem"),
            ("interrupt handling", "8086 architecture", "memory mapping"),
            ("MOSFET biasing", "operational amplifiers", "feedback loops"),
            ("modulation schemes", "noise figure", "channel capacity"),
        ],
    },
    {
        "code": "MECH",
        "name": "Mechanical Engineering",
        "description": "Thermodynamics, manufacturing, fluid mechanics, and machine design.",
        "hod": ("hod_mech", "Dr. Rajesh", "Gupta"),
        "faculty": [("prof_mech1", "Vikram", "Singh", "Senior Faculty"), ("prof_mech2", "Deepa", "Bhat", "Assistant Professor")],
        "secretary": ("sec_mech", "Rekha", "Das"),
        "students": [("stu_mech1", "Karthik", "Shetty"), ("stu_mech2", "Pooja", "Agarwal")],
        "courses": [
            ("BMECH", "B.Tech Mechanical Engineering", 4, 8, [
                ("ME201", "Engineering Thermodynamics", 2),
                ("ME301", "Fluid Mechanics", 3),
                ("ME401", "Machine Design", 4),
            ]),
            ("MMECH", "M.Tech Thermal Engineering", 2, 4, [
                ("MME101", "Heat Transfer Modeling", 1),
            ]),
        ],
        "topics": [
            ("Carnot cycle", "entropy generation", "Rankine cycle"),
            ("Bernoulli equation", "laminar flow", "boundary layer"),
            ("stress concentration", "fatigue failure", "gear trains"),
            ("conduction heat transfer", "convection coefficient", "radiation"),
            ("CNC machining", "casting defects", "welding metallurgy"),
        ],
    },
    {
        "code": "MATH",
        "name": "Mathematics",
        "description": "Pure and applied mathematics, probability, and linear algebra.",
        "hod": ("hod_math", "Dr. Sunita", "Chatterjee"),
        "faculty": [("prof_math1", "Manish", "Tiwari", "Senior Faculty")],
        "secretary": ("sec_math", "Geeta", "Bansal"),
        "students": [("stu_math1", "Ishaan", "Bose"), ("stu_math2", "Riya", "Sen")],
        "courses": [
            ("BSCM", "B.Sc Mathematics", 3, 6, [
                ("MAT101", "Linear Algebra", 1),
                ("MAT201", "Differential Equations", 2),
                ("MAT301", "Probability & Statistics", 3),
            ]),
            ("MSCM", "M.Sc Applied Mathematics", 2, 4, [
                ("MMAT101", "Functional Analysis", 1),
            ]),
        ],
        "topics": [
            ("eigenvalues", "vector spaces", "rank-nullity theorem"),
            ("Laplace transforms", "homogeneous equations", "Wronskian"),
            ("Bayes theorem", "normal distribution", "hypothesis testing"),
            ("Banach spaces", "inner product spaces", "Hilbert spaces"),
            ("convergence tests", "Taylor series", "metric spaces"),
        ],
    },
    {
        "code": "PHY",
        "name": "Physics",
        "description": "Classical mechanics, quantum physics, optics, and solid-state studies.",
        "hod": ("hod_phy", "Dr. Ramesh", "Subramanian"),
        "faculty": [("prof_phy1", "Anjali", "Kapoor", "Senior Faculty")],
        "secretary": ("sec_phy", "Shalini", "Mishra"),
        "students": [("stu_phy1", "Siddharth", "Kaur"), ("stu_phy2", "Nisha", "Ghosh")],
        "courses": [
            ("BSCP", "B.Sc Physics", 3, 6, [
                ("PHY101", "Classical Mechanics", 1),
                ("PHY201", "Quantum Mechanics", 2),
                ("PHY301", "Optics & Photonics", 3),
            ]),
            ("MSCP", "M.Sc Condensed Matter Physics", 2, 4, [
                ("MPHY101", "Solid State Physics", 1),
            ]),
        ],
        "topics": [
            ("Lagrangian mechanics", "conservation laws", "central force"),
            ("Schrodinger equation", "wave-particle duality", "tunneling"),
            ("interference", "diffraction grating", "laser coherence"),
            ("crystal lattice", "Bragg law", "band theory"),
            ("Maxwell equations", "Poynting vector", "electromagnetic waves"),
        ],
    },
    {
        "code": "MGMT",
        "name": "Management Studies",
        "description": "Business administration, finance, marketing, and organizational behavior.",
        "hod": ("hod_mgmt", "Dr. Meenakshi", "Sood"),
        "faculty": [("prof_mgmt1", "Arvind", "Mehta", "Senior Faculty"), ("prof_mgmt2", "Tanya", "Khanna", "Assistant Professor")],
        "secretary": ("sec_mgmt", "Sonia", "Malhotra"),
        "students": [("stu_mgmt1", "Nikhil", "Chopra"), ("stu_mgmt2", "Aisha", "Khan")],
        "courses": [
            ("BBA", "Bachelor of Business Administration", 3, 6, [
                ("BBA101", "Principles of Management", 1),
                ("BBA201", "Financial Accounting", 2),
                ("BBA301", "Marketing Management", 3),
            ]),
            ("MBA", "Master of Business Administration", 2, 4, [
                ("MBA101", "Strategic Management", 1),
            ]),
        ],
        "topics": [
            ("leadership styles", "organizational structure", "motivation theories"),
            ("balance sheet", "ratio analysis", "cash flow statement"),
            ("market segmentation", "pricing strategy", "brand positioning"),
            ("SWOT analysis", "Porter five forces", "corporate governance"),
            ("supply chain", "operations planning", "quality control"),
        ],
    },
]

QUESTION_STEMS = {
    "EASY": [
        (2, "Define {topic} and state one practical application."),
        (2, "List two key characteristics of {topic}."),
        (2, "What is meant by {topic}? Give a brief example."),
        (2, "State the primary purpose of {topic} in {subject}."),
    ],
    "MEDIUM": [
        (5, "Explain {topic} with the help of a neat example or diagram."),
        (5, "Compare {topic} with {alt_topic} highlighting three differences."),
        (5, "Discuss the importance and limitations of {topic} in {subject}."),
        (5, "Describe how {topic} works step by step."),
    ],
    "HARD": [
        (10, "Analyze the role of {topic} and {alt_topic} in solving real-world {subject} problems."),
        (10, "Design a comprehensive approach applying {topic} to optimize system performance in {subject}."),
        (10, "Evaluate the trade-offs between {topic} and {alt_topic} with suitable case studies."),
    ],
}

DEMO_PASSWORD = "Password@123"


def _upsert_user(
    username: str,
    first_name: str,
    last_name: str,
    role: str,
    department: Department | None = None,
    designation: str = "",
    reports_to: User | None = None,
) -> tuple[User, bool]:
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            "first_name": first_name,
            "last_name": last_name,
            "email": f"{username}@university.edu",
            "role": role,
            "department": department,
            "designation": designation,
            "reports_to": reports_to,
            "is_active": True,
        },
    )
    if created:
        user.set_password(DEMO_PASSWORD)
        user.save(update_fields=["password"])
    else:
        changed = False
        for field, val in (
            ("department", department),
            ("designation", designation),
            ("reports_to", reports_to),
        ):
            if val is not None and getattr(user, field) != val:
                setattr(user, field, val)
                changed = True
        if changed:
            user.save()
    return user, created


class Command(BaseCommand):
    help = "Seed a large, realistic multi-department university dataset (idempotent)."

    def handle(self, *args, **options):
        rng = random.Random(42)
        counts = {
            "departments": 0,
            "courses": 0,
            "subjects": 0,
            "syllabus": 0,
            "users": 0,
            "templates": 0,
            "questions": 0,
            "papers": 0,
        }

        with transaction.atomic():
            admin_user = User.objects.filter(role=User.Role.ADMIN).first()

            # University-wide Vice Principals
            vp_academic, c = _upsert_user(
                "vp_academic",
                "Dr. Vikramaditya",
                "Rao",
                User.Role.COLLEGE,
                department=None,
                designation="Vice Principal (Academics)",
                reports_to=admin_user,
            )
            counts["users"] += int(c)
            vp_admin, c = _upsert_user(
                "vp_admin",
                "Dr. Shalini",
                "Desai",
                User.Role.COLLEGE,
                department=None,
                designation="Vice Principal (Administration)",
                reports_to=admin_user,
            )
            counts["users"] += int(c)

            for dept_idx, ddata in enumerate(DEPARTMENTS_DATA):
                dept, created = Department.objects.get_or_create(
                    name=ddata["name"],
                    defaults={"code": ddata["code"], "description": ddata["description"]},
                )
                if created:
                    counts["departments"] += 1
                elif not dept.code:
                    dept.code = ddata["code"]
                    dept.save(update_fields=["code"])

                # HOD reporting to Vice Principal
                supervisor = vp_academic if dept_idx % 2 == 0 else vp_admin
                hod_u, hod_f, hod_l = ddata["hod"]
                hod, c = _upsert_user(
                    hod_u,
                    hod_f,
                    hod_l,
                    User.Role.STAFF,
                    department=dept,
                    designation="Head of Department",
                    reports_to=supervisor,
                )
                counts["users"] += int(c)

                if dept.head_id != hod.id:
                    dept.head = hod
                    dept.save(update_fields=["head"])

                # Faculty reporting to HOD
                lead_faculty = hod
                for f_idx, (fu, ff, fl, fdesig) in enumerate(ddata["faculty"]):
                    fac, c = _upsert_user(
                        fu, ff, fl, User.Role.STAFF, department=dept, designation=fdesig, reports_to=hod
                    )
                    counts["users"] += int(c)
                    if f_idx == 0:
                        lead_faculty = fac

                # Secretary reporting to HOD
                su, sf, sl = ddata["secretary"]
                _, c = _upsert_user(
                    su, sf, sl, User.Role.STAFF, department=dept, designation="Department Secretary", reports_to=hod
                )
                counts["users"] += int(c)

                # Students reporting to lead faculty
                dept_students = []
                for stu_u, stu_f, stu_l in ddata["students"]:
                    stu, c = _upsert_user(
                        stu_u, stu_f, stu_l, User.Role.STUDENT, department=dept, designation="Student", reports_to=lead_faculty
                    )
                    counts["users"] += int(c)
                    dept_students.append(stu)

                # Department-specific templates
                for tname, etype, dur, pa, pam, pb, pbm, pc, pcm, ep, mp, hp in (
                    (f"{dept.code} Mid-Sem Exam (30M)", PaperTemplate.ExamType.INTERNAL, 90, 5, 2, 2, 5, 1, 10, 40, 40, 20),
                    (f"{dept.code} Semester Final (75M)", PaperTemplate.ExamType.SEMESTER, 180, 5, 2, 5, 5, 4, 10, 30, 50, 20),
                ):
                    _, tcreated = PaperTemplate.objects.get_or_create(
                        name=tname,
                        department=dept,
                        subject=None,
                        defaults={
                            "exam_type": etype,
                            "description": f"Official {dept.name} examination pattern.",
                            "duration_minutes": dur,
                            "part_a_count": pa,
                            "part_a_marks": pam,
                            "part_b_count": pb,
                            "part_b_marks": pbm,
                            "part_c_count": pc,
                            "part_c_marks": pcm,
                            "easy_pct": ep,
                            "medium_pct": mp,
                            "hard_pct": hp,
                            "is_active": True,
                            "created_by": hod,
                        },
                    )
                    counts["templates"] += int(tcreated)

                # Courses, Subjects, Syllabus & Questions
                first_subject = None
                for c_code, c_name, years, sems, subjects in ddata["courses"]:
                    course, ccreated = Course.objects.get_or_create(
                        code=c_code,
                        defaults={
                            "department": dept,
                            "name": c_name,
                            "duration_years": years,
                            "total_semesters": sems,
                        },
                    )
                    counts["courses"] += int(ccreated)

                    for s_code, s_name, sem in subjects:
                        subj, screated = Subject.objects.get_or_create(
                            code=s_code,
                            defaults={
                                "course": course,
                                "name": s_name,
                                "semester": sem,
                                "total_units": 5,
                            },
                        )
                        counts["subjects"] += int(screated)
                        if first_subject is None:
                            first_subject = subj

                        # 5 Syllabus units per subject
                        for unit_num in range(1, 6):
                            topic_tuple = ddata["topics"][(unit_num - 1) % len(ddata["topics"])]
                            _, sy_created = Syllabus.objects.get_or_create(
                                subject=subj,
                                unit_number=unit_num,
                                defaults={
                                    "unit_title": topic_tuple[0].title(),
                                    "topics_text": ", ".join(t.title() for t in topic_tuple),
                                },
                            )
                            counts["syllabus"] += int(sy_created)

                        # Seed 10 balanced questions per subject if fewer than 10 exist
                        existing_q_count = Question.objects.filter(subject=subj).count()
                        if existing_q_count < 10:
                            plan = [
                                ("EASY", 1), ("EASY", 2), ("EASY", 3), ("EASY", 4),
                                ("MEDIUM", 1), ("MEDIUM", 3), ("MEDIUM", 5),
                                ("HARD", 2), ("HARD", 4), ("HARD", 5),
                            ]
                            for idx, (diff, unit_num) in enumerate(plan):
                                topics = ddata["topics"][(unit_num - 1) % len(ddata["topics"])]
                                topic = topics[idx % len(topics)]
                                alt_topic = topics[(idx + 1) % len(topics)]
                                marks, stem = QUESTION_STEMS[diff][idx % len(QUESTION_STEMS[diff])]
                                q_text = stem.format(topic=topic, alt_topic=alt_topic, subject=subj.name)
                                _, qcreated = Question.objects.get_or_create(
                                    subject=subj,
                                    question_text=q_text,
                                    defaults={
                                        "unit_number": unit_num,
                                        "marks": marks,
                                        "difficulty": diff,
                                        "frequency_count": rng.choice([1, 1, 2, 3]),
                                        "detected_keywords": ", ".join(extract_keywords(q_text)),
                                    },
                                )
                                counts["questions"] += int(qcreated)

                # Generate 1 sample saved paper per department for its first student
                if first_subject and dept_students:
                    sample_title = f"{dept.code} Sample Practice Paper"
                    if not GeneratedPaper.objects.filter(title=sample_title, subject=first_subject).exists():
                        sample_qs = list(Question.objects.filter(subject=first_subject)[:6])
                        if sample_qs:
                            total_m = sum(q.marks for q in sample_qs)
                            gp = GeneratedPaper.objects.create(
                                subject=first_subject,
                                title=sample_title,
                                total_marks=total_m,
                                duration_minutes=90,
                                easy_pct=40,
                                medium_pct=40,
                                hard_pct=20,
                                generated_by=dept_students[0],
                            )
                            GeneratedPaperQuestion.objects.bulk_create(
                                [
                                    GeneratedPaperQuestion(
                                        generated_paper=gp,
                                        question=q,
                                        section_name="Part A" if q.marks <= 2 else ("Part B" if q.marks <= 5 else "Part C"),
                                        question_order=i + 1,
                                        marks=q.marks,
                                    )
                                    for i, q in enumerate(sample_qs)
                                ]
                            )
                            counts["papers"] += 1

        self.stdout.write(
            self.style.SUCCESS(
                "Bulk seed complete! Added: "
                + ", ".join(f"{v} {k}" for k, v in counts.items())
                + f". (Demo password for newly created users: {DEMO_PASSWORD})"
            )
        )
