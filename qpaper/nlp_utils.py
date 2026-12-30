"""Transparent, rule-based NLP utilities for old question paper analysis.

No ML model training is used:
- pdfplumber extracts raw text from digital PDFs.
- Regex splits text into candidate questions and detects mark hints.
- Word-boundary verb dictionaries classify difficulty (Easy / Medium / Hard).
- scikit-learn TF-IDF + cosine similarity detects repeated/similar questions
  and ranks frequently asked topic keywords.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Priority order: HARD checked first, then MEDIUM, then EASY
DIFFICULTY_VERBS: dict[str, tuple[str, ...]] = {
    "HARD": (
        "critically analyze",
        "critically evaluate",
        "analyze",
        "analyse",
        "evaluate",
        "design",
        "justify",
        "critique",
        "derive",
        "prove",
        "develop",
        "construct",
        "formulate",
        "propose",
        "synthesize",
        "assess",
        "architect",
    ),
    "MEDIUM": (
        "short note",
        "short notes",
        "differentiate",
        "distinguish",
        "compare",
        "explain",
        "describe",
        "illustrate",
        "outline",
        "summarize",
        "summarise",
        "discuss",
        "apply",
        "write",
        "solve",
        "demonstrate",
        "implement",
        "calculate",
        "convert",
    ),
    "EASY": (
        "define",
        "list",
        "state",
        "name",
        "what is",
        "what are",
        "what",
        "mention",
        "identify",
        "give",
        "recall",
        "expand",
        "briefly define",
    ),
}

# Common exam boilerplate lines to ignore during PDF parsing
HEADER_NOISE_PATTERNS = (
    r"^university\b",
    r"^examination\b",
    r"^time\s*[:\-]",
    r"^max(?:imum)?\s*marks\b",
    r"^total\s*marks\b",
    r"^part\s+[a-z]\b",
    r"^section\s+[a-z0-9]\b",
    r"^answer\s+(?:all|any)\b",
    r"^note\s*[:\-]",
    r"^page\s+\d+",
    r"^reg(?:ister)?\.?\s*no\b",
    r"^semester\b",
    r"^bca\b",
    r"^\(\s*\d+\s*x\s*\d+",
    r"^or$",
)

# Leading question number markers: "Q1.", "1.", "1)", "(1)", "(a)", "a)"
QUESTION_START_RE = re.compile(
    r"^\s*(?:Q(?:uestion)?\.?\s*\d{1,3}[\.\):\-]\s*|\d{1,3}[\.\)]\s+|\(\d{1,3}\)\s+|\([a-zA-Z]\)\s+|[a-zA-Z][\.\)]\s+)",
    re.IGNORECASE,
)

# Inline marks hint like "[2 Marks]", "(5 marks)", "[10]", "(2M)"
MARKS_HINT_RE = re.compile(
    r"(?:\[\s*(\d{1,2})\s*(?:marks?|m)?\s*\]|\(\s*(\d{1,2})\s*(?:marks?|m)\s*\))",
    re.IGNORECASE,
)

EXTRA_STOP_WORDS = frozenset(
    {
        "explain",
        "define",
        "describe",
        "discuss",
        "list",
        "state",
        "write",
        "short",
        "note",
        "notes",
        "brief",
        "briefly",
        "example",
        "examples",
        "suitable",
        "following",
        "compare",
        "differentiate",
        "distinguish",
        "between",
        "various",
        "types",
        "concept",
        "concepts",
        "give",
        "mention",
        "marks",
        "mark",
        "question",
        "questions",
        "illustrate",
        "outline",
        "analyze",
        "evaluate",
        "design",
        "using",
    }
)
ALL_STOP_WORDS = ENGLISH_STOP_WORDS | EXTRA_STOP_WORDS

NEAR_DUPLICATE_THRESHOLD = 0.90
SIMILAR_THRESHOLD = 0.65


@dataclass
class SimilarityMatch:
    """Single similar question match returned by TF-IDF cosine similarity."""

    question_id: int
    question_text: str
    score: float
    is_near_duplicate: bool


def clean_text(text: str) -> str:
    """Normalize text for comparison: strip numbering, lowercase, remove punctuation."""
    if not text:
        return ""
    cleaned = QUESTION_START_RE.sub("", text.strip())
    cleaned = MARKS_HINT_RE.sub(" ", cleaned)
    cleaned = cleaned.lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def extract_keywords(text: str, max_keywords: int = 5) -> list[str]:
    """Return top non-stopword content terms from a question."""
    tokens = [
        tok
        for tok in clean_text(text).split()
        if len(tok) > 2 and tok not in ALL_STOP_WORDS and not tok.isdigit()
    ]
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(max_keywords)]


def classify_difficulty(question_text: str, marks: int | None = None) -> str:
    """Classify a question as EASY, MEDIUM, or HARD using Bloom's verb rules."""
    normalized = clean_text(question_text)

    for level in ("HARD", "MEDIUM", "EASY"):
        for verb in DIFFICULTY_VERBS[level]:
            pattern = r"\b" + re.escape(verb) + r"\b"
            if re.search(pattern, normalized):
                return level

    # Fallback based on marks when no action verb matches
    if marks is not None:
        if marks <= 2:
            return "EASY"
        if marks <= 6:
            return "MEDIUM"
        return "HARD"
    return "MEDIUM"


def _is_noise_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 4:
        return True
    lower = stripped.lower()
    return any(re.match(pat, lower) for pat in HEADER_NOISE_PATTERNS)


def _extract_marks_and_clean(text: str, default_marks: int = 5) -> tuple[str, int]:
    """Pull trailing/inline marks hints out of question text."""
    marks = default_marks
    matches = list(MARKS_HINT_RE.finditer(text))
    if matches:
        last = matches[-1]
        raw_num = last.group(1) or last.group(2)
        if raw_num and raw_num.isdigit():
            value = int(raw_num)
            if 1 <= value <= 50:
                marks = value
        text = MARKS_HINT_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip(" -:\t")
    return text, marks


def split_text_into_questions(raw_text: str, default_marks: int = 5) -> list[dict]:
    """Split extracted exam paper text into candidate structured questions."""
    if not raw_text or not raw_text.strip():
        return []

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    blocks: list[str] = []
    current_lines: list[str] = []

    for line in lines:
        if _is_noise_line(line):
            continue

        if QUESTION_START_RE.match(line):
            if current_lines:
                blocks.append(" ".join(current_lines))
            stripped_start = QUESTION_START_RE.sub("", line).strip()
            current_lines = [stripped_start] if stripped_start else []
        elif current_lines:
            current_lines.append(line)
        elif len(line.split()) >= 4:
            # Handles unnumbered single-line questions cleanly
            current_lines = [line]

    if current_lines:
        blocks.append(" ".join(current_lines))

    results: list[dict] = []
    seen_clean: set[str] = set()
    for block in blocks:
        text, marks = _extract_marks_and_clean(block, default_marks=default_marks)
        if len(text) < 10 or len(text.split()) < 3:
            continue
        cleaned = clean_text(text)
        if not cleaned or cleaned in seen_clean:
            continue
        seen_clean.add(cleaned)
        results.append(
            {
                "question_text": text,
                "marks": marks,
                "difficulty": classify_difficulty(text, marks=marks),
                "keywords": ", ".join(extract_keywords(text)),
                "unit_number": 1,
            }
        )
    return results


def extract_questions_from_pdf(pdf_file, default_marks: int = 5) -> list[dict]:
    """Extract text from a digital PDF with pdfplumber and parse questions.

    Raises ValueError with a clear user-facing message for scanned/empty PDFs
    or unreadable files.
    """
    import pdfplumber

    try:
        with pdfplumber.open(pdf_file) as pdf:
            if not pdf.pages:
                raise ValueError("The uploaded PDF has no pages.")
            page_texts = [page.extract_text() or "" for page in pdf.pages]
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            "Could not read the PDF file. Please ensure it is a valid, unencrypted PDF."
        ) from exc

    full_text = "\n".join(page_texts).strip()
    if len(full_text) < 20:
        raise ValueError(
            "No readable text was found in this PDF. It appears to be scanned or image-only. "
            "Please upload a text-based PDF or add questions manually."
        )

    questions = split_text_into_questions(full_text, default_marks=default_marks)
    if not questions:
        raise ValueError(
            "Text was found in the PDF, but no valid questions could be detected. "
            "Try numbering questions (e.g., 1. Define DBMS...) or add them manually."
        )
    return questions


def find_similar_questions(
    new_text: str,
    existing_questions: list[tuple[int, str]],
    threshold: float = SIMILAR_THRESHOLD,
    limit: int = 3,
) -> list[SimilarityMatch]:
    """Find similar existing questions using TF-IDF vectors + cosine similarity."""
    cleaned_new = clean_text(new_text)
    if not cleaned_new or not existing_questions:
        return []

    filtered = [(qid, qtext, clean_text(qtext)) for qid, qtext in existing_questions]
    filtered = [item for item in filtered if item[2]]
    if not filtered:
        return []

    corpus = [cleaned_new] + [item[2] for item in filtered]
    try:
        # Remove question verbs & boilerplate stopwords so paraphrases like
        # "Explain X" vs "Describe X" still score high on topical similarity.
        vectorizer = TfidfVectorizer(
            stop_words=list(ALL_STOP_WORDS),
            ngram_range=(1, 1),
            token_pattern=r"(?u)\b[a-zA-Z0-9]{2,}\b",
        )
        matrix = vectorizer.fit_transform(corpus)
    except ValueError:
        return []

    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    matches: list[SimilarityMatch] = []
    for (qid, qtext, _), score in zip(filtered, scores):
        score_val = float(score)
        if score_val >= threshold:
            matches.append(
                SimilarityMatch(
                    question_id=qid,
                    question_text=qtext,
                    score=round(score_val, 3),
                    is_near_duplicate=score_val >= NEAR_DUPLICATE_THRESHOLD,
                )
            )
    matches.sort(key=lambda m: m.score, reverse=True)
    return matches[:limit]


def get_top_topics(question_texts: list[str], top_n: int = 10) -> list[dict]:
    """Rank important recurring topic terms using summed TF-IDF weights."""
    cleaned_docs = [clean_text(t) for t in question_texts if clean_text(t)]
    if not cleaned_docs:
        return []

    try:
        vectorizer = TfidfVectorizer(
            stop_words=list(ALL_STOP_WORDS),
            max_features=200,
            token_pattern=r"(?u)\b[a-zA-Z]{3,}\b",
        )
        matrix = vectorizer.fit_transform(cleaned_docs)
    except ValueError:
        return []

    feature_names = vectorizer.get_feature_names_out()
    scores = matrix.sum(axis=0).A1
    ranked = sorted(
        zip(feature_names, scores),
        key=lambda item: item[1],
        reverse=True,
    )[:top_n]
    max_score = ranked[0][1] if ranked and ranked[0][1] > 0 else 1.0
    return [
        {
            "term": term.title(),
            "score": round(float(score), 2),
            "pct": round((float(score) / float(max_score)) * 100),
        }
        for term, score in ranked
        if score > 0
    ]


def analyze_subject_questions(questions_qs) -> dict:
    """Compute summary analytics for a subject's historical questions."""
    questions = list(questions_qs)
    total = len(questions)
    similar_count = sum(1 for q in questions if q.is_similar_flag or q.frequency_count > 1)
    unique_count = total - sum(1 for q in questions if q.is_similar_flag)

    difficulty_counts = Counter(q.difficulty for q in questions)
    unit_counts = Counter(q.unit_number for q in questions)
    marks_counts = Counter(q.marks for q in questions)

    difficulty_rows = []
    for code, label in (("EASY", "Easy"), ("MEDIUM", "Medium"), ("HARD", "Hard")):
        count = difficulty_counts.get(code, 0)
        pct = round((count / total) * 100) if total else 0
        difficulty_rows.append({"code": code, "label": label, "count": count, "pct": pct})

    unit_rows = []
    for unit_num in sorted(unit_counts):
        count = unit_counts[unit_num]
        pct = round((count / total) * 100) if total else 0
        unit_rows.append({"unit": unit_num, "count": count, "pct": pct})

    repeated_questions = sorted(
        [q for q in questions if q.frequency_count > 1 or q.is_similar_flag],
        key=lambda q: (q.frequency_count, q.is_similar_flag),
        reverse=True,
    )[:10]

    top_topics = get_top_topics([q.question_text for q in questions], top_n=10)

    return {
        "total": total,
        "unique_count": unique_count,
        "similar_count": similar_count,
        "difficulty_rows": difficulty_rows,
        "unit_rows": unit_rows,
        "marks_rows": sorted(marks_counts.items()),
        "repeated_questions": repeated_questions,
        "top_topics": top_topics,
    }
