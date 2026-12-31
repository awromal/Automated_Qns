"""Rule-based balanced question paper generator.

Selection principles (easy to explain in a viva):
1. Match requested section counts and marks per question.
2. Target requested Easy / Medium / Hard percentage split across the paper.
3. Spread selections round-robin across syllabus units for balanced coverage.
4. Skip candidates whose TF-IDF cosine similarity with any already-selected
   question in this paper is >= 0.50 (prevents repetitive papers).
5. Slightly favor historically frequent (important) questions with light
   randomization so regenerating produces fresh balanced papers.
6. Fall back gracefully with clear warning messages when the bank is small.
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass

from django.db import transaction

from academics.models import Subject

from .models import GeneratedPaper, GeneratedPaperQuestion, Question
from .nlp_utils import find_similar_questions

IN_PAPER_SIMILARITY_THRESHOLD = 0.50


@dataclass
class SectionSpec:
    """Blueprint specification for one section of a question paper."""

    name: str
    count: int
    marks: int


def _compute_difficulty_targets(total_slots: int, easy_pct: int, medium_pct: int, hard_pct: int) -> list[str]:
    """Convert percentages into an exact ordered list of difficulty targets."""
    if total_slots <= 0:
        return []

    raw = {
        "EASY": (total_slots * easy_pct) / 100.0,
        "MEDIUM": (total_slots * medium_pct) / 100.0,
        "HARD": (total_slots * hard_pct) / 100.0,
    }
    counts = {level: int(val) for level, val in raw.items()}
    remainder = total_slots - sum(counts.values())

    # Distribute remaining slots by largest fractional remainder
    by_fraction = sorted(raw.items(), key=lambda item: item[1] - int(item[1]), reverse=True)
    for idx in range(remainder):
        counts[by_fraction[idx % 3][0]] += 1

    # Interleave difficulty targets across the paper so sections stay balanced
    plan: list[str] = []
    order = ("EASY", "MEDIUM", "HARD")
    while len(plan) < total_slots:
        for level in order:
            if counts[level] > 0:
                plan.append(level)
                counts[level] -= 1
    return plan


def _is_diverse_against_selected(
    candidate: Question,
    selected_pairs: list[tuple[int, str]],
    threshold: float = IN_PAPER_SIMILARITY_THRESHOLD,
) -> bool:
    """Return True if candidate is not too similar to any already chosen question."""
    if not selected_pairs:
        return True
    matches = find_similar_questions(
        candidate.question_text,
        selected_pairs,
        threshold=threshold,
        limit=1,
    )
    return not matches


def _rank_candidates(candidates: list[Question], rng: random.Random) -> list[Question]:
    """Favor higher frequency_count (important topics) with gentle random variety."""
    scored = []
    for q in candidates:
        score = min(q.frequency_count, 5) * 0.35 + rng.random()
        scored.append((score, q))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored]


def _pick_question(
    pool: list[Question],
    used_ids: set[int],
    selected_pairs: list[tuple[int, str]],
    last_paper_ids: set[int],
    marks: int,
    target_difficulty: str,
    target_unit: int,
    rng: random.Random,
) -> tuple[Question | None, str | None]:
    """Pick the best matching question using clear priority fallback tiers."""
    available = [q for q in pool if q.marks == marks and q.id not in used_ids]
    if not available:
        return None, f"No unused {marks}-mark question available in the bank for this slot."

    tiers = [
        (
            "exact",
            lambda q: q.difficulty == target_difficulty
            and q.unit_number == target_unit
            and q.id not in last_paper_ids,
            True,
            None,
        ),
        (
            "diff_fresh",
            lambda q: q.difficulty == target_difficulty and q.id not in last_paper_ids,
            True,
            None,
        ),
        (
            "marks_fresh",
            lambda q: q.id not in last_paper_ids,
            True,
            f"Substituted difficulty for a {marks}-mark slot (wanted {target_difficulty.title()}).",
        ),
        (
            "diff_reuse_last",
            lambda q: q.difficulty == target_difficulty,
            True,
            f"Reused a {marks}-mark question from the previous paper due to limited pool.",
        ),
        (
            "marks_diverse",
            lambda q: True,
            True,
            f"Substituted difficulty and/or reused a recent {marks}-mark question.",
        ),
        (
            "marks_any",
            lambda q: True,
            False,
            f"Similarity check relaxed for a {marks}-mark slot because no distinct alternative remained.",
        ),
    ]

    for _, predicate, enforce_diversity, warning_msg in tiers:
        filtered = _rank_candidates([q for q in available if predicate(q)], rng)
        for candidate in filtered:
            if not enforce_diversity or _is_diverse_against_selected(candidate, selected_pairs):
                return candidate, warning_msg

    return None, f"Could not select a {marks}-mark question."


def generate_question_paper(
    *,
    subject: Subject,
    title: str,
    sections: list[SectionSpec],
    duration_minutes: int = 180,
    exam_date=None,
    easy_pct: int = 30,
    medium_pct: int = 50,
    hard_pct: int = 20,
    avoid_last_paper: bool = True,
    uploaded_pdf_only: bool = False,
    source_paper_ids: list[int] | None = None,
    generated_by=None,
    seed: int | None = None,
) -> GeneratedPaper:
    """Generate and persist a balanced, non-repetitive question paper.

    Defaults to uploaded_pdf_only=True so only questions extracted from uploaded
    PDF question papers are included (ignoring seeded/manual questions).
    Raises ValueError if no sections are requested or no matching questions exist.
    """
    active_sections = [s for s in sections if s.count > 0]
    if not active_sections:
        raise ValueError("Specify at least one section with 1 or more questions.")

    if easy_pct + medium_pct + hard_pct != 100:
        raise ValueError("Difficulty percentages (Easy + Medium + Hard) must total 100%.")

    qs = Question.objects.filter(subject=subject)
    if source_paper_ids:
        qs = qs.filter(old_paper_id__in=source_paper_ids)
    elif uploaded_pdf_only:
        qs = qs.filter(old_paper__isnull=False)

    pool = list(qs)
    if not pool:
        if source_paper_ids:
            raise ValueError(
                "No saved questions found from the selected uploaded PDF(s). "
                "Finish reviewing and saving extracted questions first."
            )
        if uploaded_pdf_only:
            raise ValueError(
                f"No questions from uploaded PDFs found for {subject.code}. "
                "Upload a PDF and save the extracted questions first (or uncheck 'Uploaded PDF questions only')."
            )
        raise ValueError(
            f"No questions found in the bank for {subject.code}. "
            "Upload an old PDF or add questions first."
        )

    last_paper_ids: set[int] = set()
    if avoid_last_paper:
        last_qs = GeneratedPaper.objects.filter(subject=subject)
        if generated_by is not None:
            last_qs = last_qs.filter(generated_by=generated_by)
        last_paper = last_qs.first()
        if last_paper:
            last_paper_ids = set(
                last_paper.paper_questions.values_list("question_id", flat=True)
            )

    total_slots = sum(s.count for s in active_sections)
    difficulty_plan = _compute_difficulty_targets(total_slots, easy_pct, medium_pct, hard_pct)

    # Round-robin syllabus units so coverage spreads evenly
    unit_numbers = list(range(1, max(subject.total_units, 1) + 1))
    rng = random.Random(seed)
    rng.shuffle(unit_numbers)

    used_ids: set[int] = set()
    selected_pairs: list[tuple[int, str]] = []
    chosen_rows: list[tuple[str, int, int, Question]] = []
    warnings: list[str] = []

    slot_idx = 0
    order = 1
    for sec in active_sections:
        for _ in range(sec.count):
            target_diff = difficulty_plan[slot_idx]
            target_unit = unit_numbers[slot_idx % len(unit_numbers)]
            question, warning = _pick_question(
                pool=pool,
                used_ids=used_ids,
                selected_pairs=selected_pairs,
                last_paper_ids=last_paper_ids,
                marks=sec.marks,
                target_difficulty=target_diff,
                target_unit=target_unit,
                rng=rng,
            )
            slot_idx += 1

            if question is None:
                warnings.append(f"{sec.name}: {warning}")
                continue

            if warning and warning not in warnings:
                warnings.append(warning)

            used_ids.add(question.id)
            selected_pairs.append((question.id, question.question_text))
            chosen_rows.append((sec.name, order, sec.marks, question))
            order += 1

    if not chosen_rows:
        raise ValueError(
            "Could not match any questions to the requested marks pattern. "
            "Check the marks available in the question bank for this subject."
        )

    actual_total_marks = sum(row[2] for row in chosen_rows)
    requested_total_marks = sum(s.count * s.marks for s in active_sections)
    if actual_total_marks < requested_total_marks:
        warnings.insert(
            0,
            f"Generated {actual_total_marks} marks out of {requested_total_marks} requested "
            "because the question bank did not contain enough matching questions.",
        )

    with transaction.atomic():
        paper = GeneratedPaper.objects.create(
            subject=subject,
            title=title.strip(),
            exam_date=exam_date,
            total_marks=actual_total_marks,
            duration_minutes=duration_minutes,
            easy_pct=easy_pct,
            medium_pct=medium_pct,
            hard_pct=hard_pct,
            warnings_text="\n".join(warnings),
            generated_by=generated_by,
        )
        GeneratedPaperQuestion.objects.bulk_create(
            [
                GeneratedPaperQuestion(
                    generated_paper=paper,
                    question=q,
                    section_name=sec_name,
                    question_order=q_order,
                    marks=q_marks,
                )
                for sec_name, q_order, q_marks, q in chosen_rows
            ]
        )
    return paper


def summarize_paper(paper: GeneratedPaper) -> dict:
    """Group sections and compute unit/difficulty coverage statistics for preview."""
    entries = list(
        paper.paper_questions.select_related("question").order_by("question_order")
    )
    sections_map: dict[str, dict] = {}
    for entry in entries:
        sec = sections_map.setdefault(
            entry.section_name,
            {"name": entry.section_name, "items": [], "total_marks": 0, "marks_each": entry.marks},
        )
        sec["items"].append(entry)
        sec["total_marks"] += entry.marks

    total = len(entries)
    diff_counts = Counter(entry.question.difficulty for entry in entries)
    unit_counts = Counter(entry.question.unit_number for entry in entries)

    difficulty_rows = [
        {
            "code": code,
            "label": label,
            "count": diff_counts.get(code, 0),
            "pct": round((diff_counts.get(code, 0) / total) * 100) if total else 0,
        }
        for code, label in (("EASY", "Easy"), ("MEDIUM", "Medium"), ("HARD", "Hard"))
    ]
    unit_rows = [
        {
            "unit": unit,
            "count": unit_counts[unit],
            "pct": round((unit_counts[unit] / total) * 100) if total else 0,
        }
        for unit in sorted(unit_counts)
    ]

    return {
        "entries": entries,
        "sections": list(sections_map.values()),
        "total_questions": total,
        "difficulty_rows": difficulty_rows,
        "unit_rows": unit_rows,
    }
