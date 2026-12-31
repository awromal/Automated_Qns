"""Views for Phase 2: Old Question Bank, PDF extraction review, CRUD & NLP analytics."""
from django.contrib import messages
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from academics.models import Subject
from accounts.decorators import role_required
from accounts.models import User

from .forms import (
    OldPaperUploadForm,
    PaperGeneratorForm,
    PaperTemplateForm,
    PasteQuestionsForm,
    QuestionForm,
)
from .generator import SectionSpec, generate_question_paper, summarize_paper
from .models import GeneratedPaper, OldQuestionPaper, PaperTemplate, Question
from .nlp_utils import (
    analyze_subject_questions,
    classify_difficulty,
    extract_keywords,
    extract_questions_from_pdf_with_meta,
    find_similar_questions,
    split_text_into_questions,
)
from .pdf_export import build_question_paper_pdf

REVIEW_SESSION_KEY = "qpaper_review_draft"
ALL_APP_ROLES = (User.Role.ADMIN, User.Role.COLLEGE, User.Role.STAFF, User.Role.STUDENT)
BANK_EDITOR_ROLES = (User.Role.ADMIN, User.Role.COLLEGE, User.Role.STAFF)
TEMPLATE_EDITOR_ROLES = (User.Role.ADMIN, User.Role.STAFF, User.Role.COLLEGE)


def _parse_pos_int(raw: str) -> int | None:
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    val = int(raw)
    return val if val > 0 else None


def _scoped_subjects(user: User):
    """Fail-closed subject scope: Admins see all; others see only their department."""
    qs = Subject.objects.select_related("course", "course__department").all()
    if user.is_admin_role:
        return qs
    if user.department_id:
        return qs.filter(course__department_id=user.department_id)
    return qs.none()


def _scoped_templates(user: User, active_only: bool = False, for_editing: bool = False):
    """Fail-closed template scope: non-admins with no department can only READ universal templates."""
    qs = PaperTemplate.objects.select_related("department", "subject", "subject__course__department", "created_by")
    if active_only:
        qs = qs.filter(is_active=True)
    if user.is_admin_role:
        return qs
    if user.department_id:
        if for_editing:
            return qs.filter(department_id=user.department_id)
        return qs.filter(Q(department__isnull=True) | Q(department_id=user.department_id))
    if for_editing:
        return qs.none()
    return qs.filter(department__isnull=True)


def _scoped_papers(user: User):
    qs = GeneratedPaper.objects.select_related("subject", "subject__course__department", "generated_by")
    if user.is_admin_role:
        return qs
    if user.is_student_role:
        return qs.filter(generated_by=user)
    if user.department_id:
        return qs.filter(subject__course__department_id=user.department_id)
    return qs.filter(generated_by=user)


def _existing_question_pairs(subject: Subject, exclude_pk: int | None = None) -> list[tuple[int, str]]:
    qs = Question.objects.filter(subject=subject)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return list(qs.values_list("id", "question_text"))


@role_required(*ALL_APP_ROLES)
def question_bank_view(request):
    """Search and filter the historical question bank (scoped to user's department)."""
    subjects = _scoped_subjects(request.user)
    questions = Question.objects.filter(subject__in=subjects).select_related(
        "subject", "subject__course__department", "old_paper", "similar_to"
    )

    query = request.GET.get("q", "").strip()
    subject_id = request.GET.get("subject", "").strip()
    unit = request.GET.get("unit", "").strip()
    difficulty = request.GET.get("difficulty", "").strip().upper()
    marks = request.GET.get("marks", "").strip()
    similar_only = request.GET.get("similar", "") == "1"

    subject_pk = _parse_pos_int(subject_id)
    unit_num = _parse_pos_int(unit)
    marks_num = _parse_pos_int(marks)
    if subject_pk is not None:
        questions = questions.filter(subject_id=subject_pk)
    if unit_num is not None:
        questions = questions.filter(unit_number=unit_num)
    if difficulty in ("EASY", "MEDIUM", "HARD"):
        questions = questions.filter(difficulty=difficulty)
    if marks_num is not None:
        questions = questions.filter(marks=marks_num)
    if similar_only:
        questions = questions.filter(Q(is_similar_flag=True) | Q(frequency_count__gt=1))
    if query:
        questions = questions.filter(
            Q(question_text__icontains=query) | Q(detected_keywords__icontains=query)
        )

    total_count = questions.count()
    context = {
        "questions": questions[:200],
        "total_count": total_count,
        "subjects": subjects,
        "difficulty_choices": Question.Difficulty.choices,
        "filters": {
            "q": query,
            "subject": subject_id,
            "unit": unit,
            "difficulty": difficulty,
            "marks": marks,
            "similar": similar_only,
        },
        "has_draft": REVIEW_SESSION_KEY in request.session,
    }
    return render(request, "qpaper/question_bank.html", context)


def _build_review_draft(subject: Subject, extracted: list[dict], paper_id: int | None) -> dict:
    """Attach TF-IDF similarity matches against same-subject questions for review."""
    existing_pairs = _existing_question_pairs(subject)
    draft_items = []
    for idx, item in enumerate(extracted):
        matches = find_similar_questions(item["question_text"], existing_pairs, limit=1)
        best = matches[0] if matches else None
        draft_items.append(
            {
                "index": idx,
                "question_text": item["question_text"],
                "marks": item["marks"],
                "difficulty": item["difficulty"],
                "keywords": item["keywords"],
                "unit_number": min(item["unit_number"], subject.total_units),
                "match_id": best.question_id if best else None,
                "match_text": best.question_text[:140] if best else "",
                "match_score": round(best.score * 100) if best else 0,
                "is_near_duplicate": best.is_near_duplicate if best else False,
            }
        )
    return {"paper_id": paper_id, "subject_id": subject.id, "items": draft_items}


@role_required(*BANK_EDITOR_ROLES)
def upload_old_paper_view(request):
    """Upload a text-based PDF OR paste question text for NLP extraction & review."""
    active_tab = "pdf"
    subjects_qs = _scoped_subjects(request.user)
    form = OldPaperUploadForm(subjects_qs=subjects_qs)
    paste_form = PasteQuestionsForm(subjects_qs=subjects_qs)

    if request.method == "POST":
        if request.POST.get("import_mode") == "paste":
            active_tab = "paste"
            paste_form = PasteQuestionsForm(request.POST, subjects_qs=subjects_qs)
            if paste_form.is_valid():
                subject = paste_form.cleaned_data["subject"]
                default_marks = paste_form.cleaned_data["default_marks"]
                raw_text = paste_form.cleaned_data["raw_text"]
                extracted = split_text_into_questions(raw_text, default_marks=default_marks)
                if not extracted:
                    messages.error(
                        request,
                        "No valid questions detected in the pasted text. "
                        "Try numbering each question (e.g., 1. Define DBMS...).",
                    )
                else:
                    request.session[REVIEW_SESSION_KEY] = _build_review_draft(
                        subject=subject,
                        extracted=extracted,
                        paper_id=None,
                    )
                    messages.success(
                        request,
                        f"Extracted {len(extracted)} candidate question(s) from pasted text. "
                        "Review and adjust tags before saving.",
                    )
                    return redirect("qpaper:review_extracted")
        else:
            form = OldPaperUploadForm(request.POST, request.FILES, subjects_qs=subjects_qs)
            if form.is_valid():
                default_marks = form.cleaned_data["default_marks"]
                old_paper = form.save(commit=False)
                old_paper.uploaded_by = request.user
                old_paper.save()

                try:
                    old_paper.pdf_file.open("rb")
                    extracted, used_ocr = extract_questions_from_pdf_with_meta(
                        old_paper.pdf_file, default_marks=default_marks
                    )
                    old_paper.pdf_file.close()
                except ValueError as exc:
                    # Clean up invalid/scanned upload so no orphan file remains
                    old_paper.pdf_file.delete(save=False)
                    old_paper.delete()
                    messages.error(request, str(exc))
                else:
                    request.session[REVIEW_SESSION_KEY] = _build_review_draft(
                        subject=old_paper.subject,
                        extracted=extracted,
                        paper_id=old_paper.id,
                    )
                    if used_ocr:
                        messages.warning(
                            request,
                            f"Scanned PDF detected — extracted {len(extracted)} question(s) using offline OCR. "
                            "Please check spelling, marks, and units carefully before saving.",
                        )
                    else:
                        messages.success(
                            request,
                            f"Extracted {len(extracted)} candidate question(s) from the PDF. "
                            "Review and adjust tags before saving to the question bank.",
                        )
                    return redirect("qpaper:review_extracted")

    return render(
        request,
        "qpaper/upload_paper.html",
        {
            "form": form,
            "paste_form": paste_form,
            "active_tab": active_tab,
            "old_papers": OldQuestionPaper.objects.filter(subject__in=subjects_qs).select_related("subject")[:20],
            "has_draft": REVIEW_SESSION_KEY in request.session,
        },
    )


@role_required(*BANK_EDITOR_ROLES)
def review_extracted_view(request):
    """Editable review screen before committing extracted questions to the database."""
    draft = request.session.get(REVIEW_SESSION_KEY)
    if not draft:
        messages.info(request, "No extracted draft found. Upload a PDF or paste questions first.")
        return redirect("qpaper:upload_paper")

    subjects_qs = _scoped_subjects(request.user)
    old_paper = None
    if draft.get("paper_id") is not None:
        old_paper = get_object_or_404(
            OldQuestionPaper.objects.filter(subject__in=subjects_qs).select_related("subject"),
            pk=draft["paper_id"],
        )
        subject = old_paper.subject
    else:
        subject = get_object_or_404(subjects_qs, pk=draft["subject_id"])

    items = draft["items"]
    unit_range = list(range(1, subject.total_units + 1))

    if request.method == "POST":
        if request.POST.get("action") == "discard":
            request.session.pop(REVIEW_SESSION_KEY, None)
            messages.info(request, "Extraction draft discarded.")
            return redirect("qpaper:upload_paper")

        saved_count = 0
        merged_count = 0
        existing_pairs = _existing_question_pairs(subject)

        with transaction.atomic():
            for item in items:
                idx = item["index"]
                if request.POST.get(f"include_{idx}") != "on":
                    continue

                text = request.POST.get(f"text_{idx}", "").strip()
                if not text:
                    continue

                try:
                    unit_number = int(request.POST.get(f"unit_{idx}", 1))
                except ValueError:
                    unit_number = 1
                unit_number = max(1, min(unit_number, subject.total_units))

                try:
                    marks = int(request.POST.get(f"marks_{idx}", 5))
                except ValueError:
                    marks = 5
                marks = max(1, min(marks, 100))

                difficulty = request.POST.get(f"difficulty_{idx}", "MEDIUM").upper()
                if difficulty not in ("EASY", "MEDIUM", "HARD"):
                    difficulty = classify_difficulty(text, marks=marks)

                row_action = request.POST.get(f"mode_{idx}", "save")
                match_id = item.get("match_id")

                if row_action == "merge" and match_id:
                    updated = Question.objects.filter(pk=match_id, subject=subject).update(
                        frequency_count=F("frequency_count") + 1
                    )
                    if updated:
                        merged_count += 1
                        continue

                matches = find_similar_questions(text, existing_pairs, limit=1)
                best = matches[0] if matches else None

                new_q = Question.objects.create(
                    old_paper=old_paper,
                    subject=subject,
                    unit_number=unit_number,
                    marks=marks,
                    question_text=text,
                    difficulty=difficulty,
                    frequency_count=1,
                    detected_keywords=", ".join(extract_keywords(text)),
                    is_similar_flag=bool(best),
                    similar_to_id=best.question_id if best else None,
                )
                existing_pairs.append((new_q.id, new_q.question_text))
                saved_count += 1

        request.session.pop(REVIEW_SESSION_KEY, None)
        messages.success(
            request,
            f"Saved {saved_count} new question(s) and merged {merged_count} repeated question(s).",
        )
        return redirect(f"{reverse('qpaper:bank')}?subject={subject.id}")

    return render(
        request,
        "qpaper/review_extracted.html",
        {
            "old_paper": old_paper,
            "subject": subject,
            "items": items,
            "unit_range": unit_range,
            "difficulty_choices": Question.Difficulty.choices,
        },
    )


@role_required(*BANK_EDITOR_ROLES)
@require_POST
def delete_old_paper_view(request, pk: int):
    """Delete an uploaded old paper record and its file (keeps extracted questions)."""
    subjects_qs = _scoped_subjects(request.user)
    paper = get_object_or_404(OldQuestionPaper.objects.filter(subject__in=subjects_qs), pk=pk)
    label = str(paper)
    paper.pdf_file.delete(save=False)
    paper.delete()
    messages.info(request, f"Removed uploaded PDF record: {label}.")
    return redirect("qpaper:upload_paper")


@role_required(*BANK_EDITOR_ROLES)
def question_create_view(request):
    """Add a question manually with automatic verb difficulty & similarity check."""
    subjects_qs = _scoped_subjects(request.user)
    form = QuestionForm(request.POST or None, subjects_qs=subjects_qs)
    similar_matches = []

    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)
        if form.cleaned_data.get("auto_classify"):
            question.difficulty = classify_difficulty(question.question_text, marks=question.marks)
        question.detected_keywords = ", ".join(extract_keywords(question.question_text))

        existing_pairs = _existing_question_pairs(question.subject)
        similar_matches = find_similar_questions(question.question_text, existing_pairs, limit=3)

        # Prompt confirmation when near-duplicate/similar matches exist
        if similar_matches and not form.cleaned_data.get("confirm_duplicate"):
            data = form.data.copy()
            data["confirm_duplicate"] = "on"
            form = QuestionForm(data=data, subjects_qs=subjects_qs)
            messages.warning(
                request,
                "Similar question(s) were found in this subject. "
                "You can increment the existing question's count or click 'Save as New Question Anyway'.",
            )
            return render(
                request,
                "qpaper/question_form.html",
                {
                    "form": form,
                    "page_title": "Add Question",
                    "submit_label": "Save as New Question Anyway",
                    "similar_matches": similar_matches,
                },
            )

        if similar_matches:
            question.is_similar_flag = True
            question.similar_to_id = similar_matches[0].question_id

        question.save()
        messages.success(
            request,
            f"Question saved ({question.get_difficulty_display()}, {question.marks} marks).",
        )
        return redirect(f"{reverse('qpaper:bank')}?subject={question.subject_id}")

    return render(
        request,
        "qpaper/question_form.html",
        {
            "form": form,
            "page_title": "Add Question",
            "submit_label": "Save Question",
            "similar_matches": similar_matches,
        },
    )


@role_required(*BANK_EDITOR_ROLES)
@require_POST
def increment_question_frequency_view(request, pk: int):
    """Increment frequency_count on an existing repeated question instead of duplicating."""
    subjects_qs = _scoped_subjects(request.user)
    question = get_object_or_404(Question.objects.filter(subject__in=subjects_qs), pk=pk)
    Question.objects.filter(pk=question.pk).update(frequency_count=F("frequency_count") + 1)
    question.refresh_from_db()
    messages.success(
        request,
        f"Marked as repeated! Frequency count is now {question.frequency_count}.",
    )
    return redirect(f"{reverse('qpaper:bank')}?subject={question.subject_id}")


@role_required(*BANK_EDITOR_ROLES)
def question_edit_view(request, pk: int):
    """Edit an existing question and optionally re-run verb-based difficulty tagging."""
    subjects_qs = _scoped_subjects(request.user)
    question = get_object_or_404(Question.objects.filter(subject__in=subjects_qs), pk=pk)
    form = QuestionForm(request.POST or None, instance=question, subjects_qs=subjects_qs)
    if request.method != "POST":
        form.fields["auto_classify"].initial = False

    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        if form.cleaned_data.get("auto_classify"):
            updated.difficulty = classify_difficulty(updated.question_text, marks=updated.marks)
        updated.detected_keywords = ", ".join(extract_keywords(updated.question_text))

        existing_pairs = _existing_question_pairs(updated.subject, exclude_pk=updated.pk)
        matches = find_similar_questions(updated.question_text, existing_pairs, limit=1)
        updated.is_similar_flag = bool(matches)
        updated.similar_to_id = matches[0].question_id if matches else None

        updated.save()
        messages.success(request, "Question updated.")
        return redirect(f"{reverse('qpaper:bank')}?subject={updated.subject_id}")

    return render(
        request,
        "qpaper/question_form.html",
        {
            "form": form,
            "question": question,
            "page_title": "Edit Question",
            "submit_label": "Save Changes",
            "similar_matches": [],
        },
    )


@role_required(*BANK_EDITOR_ROLES)
def question_delete_view(request, pk: int):
    """Confirm and delete a question using POST (protected if used in a saved paper)."""
    from django.db.models import ProtectedError

    subjects_qs = _scoped_subjects(request.user)
    question = get_object_or_404(
        Question.objects.filter(subject__in=subjects_qs).select_related("subject"), pk=pk
    )
    if request.method == "POST":
        subject_id = question.subject_id
        try:
            question.delete()
        except ProtectedError:
            messages.error(
                request,
                "Cannot delete this question because it is already included in one or more saved question papers.",
            )
            return redirect(f"{reverse('qpaper:bank')}?subject={subject_id}")
        messages.info(request, "Question deleted from the bank.")
        return redirect(f"{reverse('qpaper:bank')}?subject={subject_id}")
    return render(request, "qpaper/question_confirm_delete.html", {"question": question})


@role_required(*ALL_APP_ROLES)
def analytics_view(request):
    """Display NLP analysis: important topics, repeated questions, unit & difficulty balance."""
    subjects = _scoped_subjects(request.user)
    selected_subject = None
    subject_id = request.GET.get("subject", "").strip()

    if subject_id.isdigit():
        selected_subject = subjects.filter(pk=int(subject_id)).first()
    if selected_subject is None and subjects.exists():
        selected_subject = subjects.first()

    if selected_subject:
        qs = Question.objects.filter(subject=selected_subject).select_related("similar_to")
    else:
        qs = Question.objects.none()

    analysis = analyze_subject_questions(qs)
    return render(
        request,
        "qpaper/analytics.html",
        {
            "subjects": subjects,
            "selected_subject": selected_subject,
            "analysis": analysis,
        },
    )


@role_required(*ALL_APP_ROLES)
def generate_paper_view(request):
    """Configure a paper blueprint (or pick a department/university template) and generate."""
    from django.db.models import Count

    scoped_subjects = list(_scoped_subjects(request.user))
    active_templates = list(_scoped_templates(request.user, active_only=True))
    initial: dict = {"uploaded_pdf_only": False}
    default_subject = scoped_subjects[0] if scoped_subjects else None
    if default_subject:
        initial["subject"] = default_subject

    selected_template = None
    tpl_pk = _parse_pos_int(request.GET.get("template", "").strip())
    if tpl_pk is not None:
        selected_template = next((t for t in active_templates if t.pk == tpl_pk), None)

    if selected_template:
        initial.update(
            {
                "template": selected_template,
                "title": selected_template.name,
                "duration_minutes": selected_template.duration_minutes,
                "part_a_count": selected_template.part_a_count,
                "part_a_marks": selected_template.part_a_marks,
                "part_b_count": selected_template.part_b_count,
                "part_b_marks": selected_template.part_b_marks,
                "part_c_count": selected_template.part_c_count,
                "part_c_marks": selected_template.part_c_marks,
                "easy_pct": selected_template.easy_pct,
                "medium_pct": selected_template.medium_pct,
                "hard_pct": selected_template.hard_pct,
            }
        )
        if selected_template.subject_id:
            initial["subject"] = selected_template.subject

    form = PaperGeneratorForm(request.POST or None, user=request.user, initial=initial)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        sections = [
            SectionSpec("Part A", data["part_a_count"], data["part_a_marks"]),
            SectionSpec("Part B", data["part_b_count"], data["part_b_marks"]),
            SectionSpec("Part C", data["part_c_count"], data["part_c_marks"]),
        ]
        source_paper_ids = [p.id for p in data["source_papers"]] or None
        try:
            paper = generate_question_paper(
                subject=data["subject"],
                title=data["title"],
                sections=sections,
                duration_minutes=data["duration_minutes"],
                exam_date=data["exam_date"],
                easy_pct=data["easy_pct"],
                medium_pct=data["medium_pct"],
                hard_pct=data["hard_pct"],
                avoid_last_paper=data["avoid_last_paper"],
                uploaded_pdf_only=data["uploaded_pdf_only"],
                source_paper_ids=source_paper_ids,
                generated_by=request.user,
            )
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            if paper.warning_list():
                messages.warning(
                    request,
                    "Question paper generated with adjustment notice(s). Review the warnings below.",
                )
            else:
                messages.success(
                    request,
                    f"Generated balanced {paper.total_marks}-mark question paper for {paper.subject.code}.",
                )
            return redirect("qpaper:paper_preview", pk=paper.pk)

    # Dynamic bank readiness breakdown showing Uploaded PDF counts vs Total
    subject_summaries = []
    for subj in scoped_subjects:
        pdf_qs = Question.objects.filter(subject=subj, old_paper__isnull=False)
        marks_breakdown = list(
            pdf_qs.values("marks").annotate(cnt=Count("id")).order_by("marks")
        )
        pdf_total = pdf_qs.count()
        all_total = Question.objects.filter(subject=subj).count()
        subject_summaries.append(
            {
                "subject": subj,
                "pdf_total": pdf_total,
                "excluded_total": max(all_total - pdf_total, 0),
                "marks_breakdown": marks_breakdown,
            }
        )

    templates_map = {str(t.pk): t.to_blueprint_dict() for t in active_templates}
    return render(
        request,
        "qpaper/generate_paper.html",
        {
            "form": form,
            "subject_summaries": subject_summaries,
            "active_templates": active_templates,
            "templates_map": templates_map,
        },
    )


@role_required(*TEMPLATE_EDITOR_ROLES)
def template_list_view(request):
    """List reusable exam paper templates scoped by user role & department."""
    templates = _scoped_templates(request.user, for_editing=False).order_by("department__name", "exam_type", "name")
    return render(request, "qpaper/template_list.html", {"templates": templates})


@role_required(*TEMPLATE_EDITOR_ROLES)
def template_create_view(request):
    """Create a new reusable exam paper template."""
    form = PaperTemplateForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        tpl = form.save(commit=False)
        if not request.user.is_admin_role and request.user.department_id:
            tpl.department_id = request.user.department_id
        tpl.created_by = request.user
        tpl.save()
        messages.success(request, f"Created template '{tpl.name}' ({tpl.total_marks} marks).")
        return redirect("qpaper:template_list")
    return render(
        request,
        "qpaper/template_form.html",
        {
            "form": form,
            "page_title": "Create Paper Template",
            "submit_label": "Save Template",
        },
    )


@role_required(*TEMPLATE_EDITOR_ROLES)
def template_edit_view(request, pk: int):
    """Edit an existing exam paper template (scoped to department authority)."""
    tpl = get_object_or_404(_scoped_templates(request.user, for_editing=True), pk=pk)
    form = PaperTemplateForm(request.POST or None, instance=tpl, user=request.user)
    if request.method == "POST" and form.is_valid():
        tpl = form.save(commit=False)
        if not request.user.is_admin_role:
            tpl.department_id = request.user.department_id
        tpl.save()
        messages.success(request, f"Updated template '{tpl.name}'.")
        return redirect("qpaper:template_list")
    return render(
        request,
        "qpaper/template_form.html",
        {
            "form": form,
            "template_obj": tpl,
            "page_title": "Edit Paper Template",
            "submit_label": "Save Changes",
        },
    )


@role_required(*TEMPLATE_EDITOR_ROLES)
def template_delete_view(request, pk: int):
    """Confirm and delete an exam paper template (scoped to department authority)."""
    tpl = get_object_or_404(_scoped_templates(request.user, for_editing=True), pk=pk)
    if request.method == "POST":
        name = tpl.name
        tpl.delete()
        messages.info(request, f"Deleted template '{name}'.")
        return redirect("qpaper:template_list")
    return render(request, "qpaper/template_confirm_delete.html", {"template_obj": tpl})


@role_required(*ALL_APP_ROLES)
def paper_list_view(request):
    """History of generated question papers scoped by user role & ownership."""
    papers = _scoped_papers(request.user)
    return render(request, "qpaper/paper_list.html", {"papers": papers})


@role_required(*ALL_APP_ROLES)
def paper_preview_view(request, pk: int):
    """Preview a generated question paper (ownership/department scoped)."""
    paper = get_object_or_404(_scoped_papers(request.user), pk=pk)
    summary = summarize_paper(paper)
    return render(
        request,
        "qpaper/paper_preview.html",
        {
            "paper": paper,
            "summary": summary,
            "warnings": paper.warning_list(),
        },
    )


@role_required(*ALL_APP_ROLES)
@require_POST
def paper_regenerate_view(request, pk: int):
    """Generate a fresh variation using the exact same blueprint as an existing paper."""
    source = get_object_or_404(_scoped_papers(request.user), pk=pk)
    summary = summarize_paper(source)
    sections = [
        SectionSpec(sec["name"], len(sec["items"]), sec["marks_each"])
        for sec in summary["sections"]
    ]
    all_from_pdf = bool(summary["entries"]) and all(
        e.question.old_paper_id is not None for e in summary["entries"]
    )
    try:
        new_paper = generate_question_paper(
            subject=source.subject,
            title=source.title,
            sections=sections,
            duration_minutes=source.duration_minutes,
            exam_date=source.exam_date,
            easy_pct=source.easy_pct,
            medium_pct=source.medium_pct,
            hard_pct=source.hard_pct,
            avoid_last_paper=True,
            uploaded_pdf_only=all_from_pdf,
            generated_by=request.user,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("qpaper:paper_preview", pk=source.pk)

    messages.success(request, "Generated a fresh variation using the same blueprint.")
    return redirect("qpaper:paper_preview", pk=new_paper.pk)


@role_required(*ALL_APP_ROLES)
def paper_download_pdf_view(request, pk: int):
    """Export a generated question paper as a printable A4 PDF using ReportLab."""
    paper = get_object_or_404(_scoped_papers(request.user), pk=pk)
    pdf_bytes = build_question_paper_pdf(paper)
    filename = slugify(f"{paper.subject.code}-{paper.title}") or f"question-paper-{paper.pk}"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
    return response


@role_required(*ALL_APP_ROLES)
def paper_delete_view(request, pk: int):
    """Confirm and delete a saved generated paper (ownership/department scoped)."""
    paper = get_object_or_404(_scoped_papers(request.user), pk=pk)
    if request.method == "POST":
        paper.delete()
        messages.info(request, "Saved question paper deleted.")
        return redirect("qpaper:paper_list")
    return render(request, "qpaper/paper_confirm_delete.html", {"paper": paper})
