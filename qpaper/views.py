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

from .forms import OldPaperUploadForm, PaperGeneratorForm, QuestionForm
from .generator import SectionSpec, generate_question_paper, summarize_paper
from .models import GeneratedPaper, OldQuestionPaper, Question
from .nlp_utils import (
    analyze_subject_questions,
    classify_difficulty,
    extract_keywords,
    extract_questions_from_pdf,
    find_similar_questions,
)
from .pdf_export import build_question_paper_pdf

REVIEW_SESSION_KEY = "qpaper_review_draft"


def _existing_question_pairs(subject: Subject, exclude_pk: int | None = None) -> list[tuple[int, str]]:
    qs = Question.objects.filter(subject=subject)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return list(qs.values_list("id", "question_text"))


@role_required(User.Role.STUDENT)
def question_bank_view(request):
    """Search and filter the historical question bank."""
    subjects = Subject.objects.select_related("course").all()
    questions = Question.objects.select_related("subject", "old_paper", "similar_to").all()

    query = request.GET.get("q", "").strip()
    subject_id = request.GET.get("subject", "").strip()
    unit = request.GET.get("unit", "").strip()
    difficulty = request.GET.get("difficulty", "").strip().upper()
    marks = request.GET.get("marks", "").strip()
    similar_only = request.GET.get("similar", "") == "1"

    if subject_id.isdigit():
        questions = questions.filter(subject_id=int(subject_id))
    if unit.isdigit():
        questions = questions.filter(unit_number=int(unit))
    if difficulty in ("EASY", "MEDIUM", "HARD"):
        questions = questions.filter(difficulty=difficulty)
    if marks.isdigit():
        questions = questions.filter(marks=int(marks))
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


@role_required(User.Role.STUDENT)
def upload_old_paper_view(request):
    """Upload a text-based PDF, extract candidate questions via pdfplumber & NLP."""
    form = OldPaperUploadForm(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        default_marks = form.cleaned_data["default_marks"]
        old_paper = form.save(commit=False)
        old_paper.uploaded_by = request.user
        old_paper.save()

        try:
            old_paper.pdf_file.open("rb")
            extracted = extract_questions_from_pdf(old_paper.pdf_file, default_marks=default_marks)
            old_paper.pdf_file.close()
        except ValueError as exc:
            # Clean up invalid/scanned upload so no orphan file remains
            old_paper.pdf_file.delete(save=False)
            old_paper.delete()
            messages.error(request, str(exc))
            return render(
                request,
                "qpaper/upload_paper.html",
                {
                    "form": form,
                    "old_papers": OldQuestionPaper.objects.select_related("subject").all()[:20],
                    "has_draft": REVIEW_SESSION_KEY in request.session,
                },
            )

        existing_pairs = _existing_question_pairs(old_paper.subject)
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
                    "unit_number": min(item["unit_number"], old_paper.subject.total_units),
                    "match_id": best.question_id if best else None,
                    "match_text": best.question_text[:140] if best else "",
                    "match_score": round(best.score * 100) if best else 0,
                    "is_near_duplicate": best.is_near_duplicate if best else False,
                }
            )

        request.session[REVIEW_SESSION_KEY] = {
            "paper_id": old_paper.id,
            "subject_id": old_paper.subject_id,
            "items": draft_items,
        }
        messages.success(
            request,
            f"Extracted {len(draft_items)} candidate question(s) from the PDF. "
            "Review and adjust tags before saving to the question bank.",
        )
        return redirect("qpaper:review_extracted")

    return render(
        request,
        "qpaper/upload_paper.html",
        {
            "form": form,
            "old_papers": OldQuestionPaper.objects.select_related("subject").all()[:20],
            "has_draft": REVIEW_SESSION_KEY in request.session,
        },
    )


@role_required(User.Role.STUDENT)
def review_extracted_view(request):
    """Editable review screen before committing extracted PDF questions to MySQL."""
    draft = request.session.get(REVIEW_SESSION_KEY)
    if not draft:
        messages.info(request, "No extracted PDF draft found. Upload a question paper PDF first.")
        return redirect("qpaper:upload_paper")

    old_paper = get_object_or_404(OldQuestionPaper.objects.select_related("subject"), pk=draft["paper_id"])
    subject = old_paper.subject
    items = draft["items"]
    unit_range = list(range(1, subject.total_units + 1))

    if request.method == "POST":
        if request.POST.get("action") == "discard":
            request.session.pop(REVIEW_SESSION_KEY, None)
            messages.info(request, "Extraction draft discarded. The uploaded PDF remains in history.")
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


@role_required(User.Role.STUDENT)
@require_POST
def delete_old_paper_view(request, pk: int):
    """Delete an uploaded old paper record and its file (keeps extracted questions)."""
    paper = get_object_or_404(OldQuestionPaper, pk=pk)
    label = str(paper)
    paper.pdf_file.delete(save=False)
    paper.delete()
    messages.info(request, f"Removed uploaded PDF record: {label}.")
    return redirect("qpaper:upload_paper")


@role_required(User.Role.STUDENT)
def question_create_view(request):
    """Add a question manually with automatic verb difficulty & similarity check."""
    form = QuestionForm(request.POST or None)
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
            form = QuestionForm(data=data)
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


@role_required(User.Role.STUDENT)
@require_POST
def increment_question_frequency_view(request, pk: int):
    """Increment frequency_count on an existing repeated question instead of duplicating."""
    question = get_object_or_404(Question, pk=pk)
    Question.objects.filter(pk=pk).update(frequency_count=F("frequency_count") + 1)
    question.refresh_from_db()
    messages.success(
        request,
        f"Marked as repeated! Frequency count is now {question.frequency_count}.",
    )
    return redirect(f"{reverse('qpaper:bank')}?subject={question.subject_id}")


@role_required(User.Role.STUDENT)
def question_edit_view(request, pk: int):
    """Edit an existing question and optionally re-run verb-based difficulty tagging."""
    question = get_object_or_404(Question, pk=pk)
    form = QuestionForm(request.POST or None, instance=question)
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


@role_required(User.Role.STUDENT)
def question_delete_view(request, pk: int):
    """Confirm and delete a question using POST."""
    question = get_object_or_404(Question.objects.select_related("subject"), pk=pk)
    if request.method == "POST":
        subject_id = question.subject_id
        question.delete()
        messages.info(request, "Question deleted from the bank.")
        return redirect(f"{reverse('qpaper:bank')}?subject={subject_id}")
    return render(request, "qpaper/question_confirm_delete.html", {"question": question})


@role_required(User.Role.STUDENT)
def analytics_view(request):
    """Display NLP analysis: important topics, repeated questions, unit & difficulty balance."""
    subjects = Subject.objects.select_related("course").all()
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


@role_required(User.Role.STUDENT)
def generate_paper_view(request):
    """Configure a paper blueprint and generate a balanced, non-repetitive paper."""
    initial = {}
    default_subject = Subject.objects.filter(code="BCA301").first() or Subject.objects.first()
    if default_subject:
        initial["subject"] = default_subject

    form = PaperGeneratorForm(request.POST or None, initial=initial)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        sections = [
            SectionSpec("Part A", data["part_a_count"], data["part_a_marks"]),
            SectionSpec("Part B", data["part_b_count"], data["part_b_marks"]),
            SectionSpec("Part C", data["part_c_count"], data["part_c_marks"]),
        ]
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

    # Helpful bank availability summary per subject
    subject_summaries = []
    for subj in Subject.objects.select_related("course").all():
        qs = Question.objects.filter(subject=subj)
        subject_summaries.append(
            {
                "subject": subj,
                "total": qs.count(),
                "m2": qs.filter(marks=2).count(),
                "m5": qs.filter(marks=5).count(),
                "m10": qs.filter(marks=10).count(),
            }
        )

    return render(
        request,
        "qpaper/generate_paper.html",
        {
            "form": form,
            "subject_summaries": subject_summaries,
        },
    )


@role_required(User.Role.STUDENT)
def paper_list_view(request):
    """History of previously generated question papers."""
    papers = GeneratedPaper.objects.select_related("subject", "generated_by").all()
    return render(request, "qpaper/paper_list.html", {"papers": papers})


@role_required(User.Role.STUDENT)
def paper_preview_view(request, pk: int):
    """Preview a generated question paper along with unit & difficulty breakdown."""
    paper = get_object_or_404(
        GeneratedPaper.objects.select_related("subject", "generated_by"),
        pk=pk,
    )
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


@role_required(User.Role.STUDENT)
@require_POST
def paper_regenerate_view(request, pk: int):
    """Generate a fresh variation using the exact same blueprint as an existing paper."""
    source = get_object_or_404(GeneratedPaper.objects.select_related("subject"), pk=pk)
    summary = summarize_paper(source)
    sections = [
        SectionSpec(sec["name"], len(sec["items"]), sec["marks_each"])
        for sec in summary["sections"]
    ]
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
            generated_by=request.user,
        )
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("qpaper:paper_preview", pk=source.pk)

    messages.success(request, "Generated a fresh variation using the same blueprint.")
    return redirect("qpaper:paper_preview", pk=new_paper.pk)


@role_required(User.Role.STUDENT)
def paper_download_pdf_view(request, pk: int):
    """Export a generated question paper as a printable A4 PDF using ReportLab."""
    paper = get_object_or_404(
        GeneratedPaper.objects.select_related("subject"),
        pk=pk,
    )
    pdf_bytes = build_question_paper_pdf(paper)
    filename = slugify(f"{paper.subject.code}-{paper.title}") or f"question-paper-{paper.pk}"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}.pdf"'
    return response


@role_required(User.Role.STUDENT)
def paper_delete_view(request, pk: int):
    """Confirm and delete a saved generated paper."""
    paper = get_object_or_404(GeneratedPaper.objects.select_related("subject"), pk=pk)
    if request.method == "POST":
        paper.delete()
        messages.info(request, "Saved question paper deleted.")
        return redirect("qpaper:paper_list")
    return render(request, "qpaper/paper_confirm_delete.html", {"paper": paper})
