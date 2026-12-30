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
    r"^(?:i|ii|iii|iv|v|vi|vii|viii)\s+semester\b",
    r"\bdegree\s+examination\b",
    r"\binstructions\s+to\s+candidates\b",
    r"^time\s*[:\-]",
    r"^duration\s*[:\-]",
    r"^max(?:imum)?\.?\s*marks\b",
    r"^total\s*marks\b",
    r"^part[\s\-]+[a-z]\b",
    r"^section[\s\-]+[a-z0-9]\b",
    r"^answer\s+(?:all|any)\b",
    r"^note\s*[:\-]",
    r"^page\s+\d+",
    r"^reg(?:ister)?\.?\s*no\b",
    r"^semester\b",
    r"^b\.?c\.?a\.?\b",
    r"^\(\s*\d+\s*[x\*]\s*\d+",
    r"^or$",
)

# Section header detection (e.g. "SECTION-A", "PART B")
SECTION_HEADER_RE = re.compile(r"\b(?:SECTION|PART)[\s\-]+[A-Z0-9]\b", re.IGNORECASE)

# Section-level marks hints: "(5 x 2 = 10)", "5*2=10", "2 marks each", "carries 6 marks"
SECTION_MULTIPLY_MARKS_RE = re.compile(r"(\d{1,2})\s*[x\*]\s*(\d{1,2})\s*=\s*(\d{1,3})", re.IGNORECASE)
SECTION_EACH_MARKS_RE = re.compile(
    r"(?:(\d{1,2})\s*marks?\s*each|each\s*(?:question\s*)?carries\s*(\d{1,2})\s*marks?)",
    re.IGNORECASE,
)

# Leading question number markers: "Q1.", "1.", "1)", "(1)", "(a)", "a)"
QUESTION_START_RE = re.compile(
    r"^\s*(?:Q(?:uestion)?\.?\s*\d{1,3}[\.\):\-]\s*|\d{1,3}[\.\)]\s+|\(\d{1,3}\)\s+|\([a-zA-Z]\)\s+|[a-zA-Z][\.\)]\s+)",
    re.IGNORECASE,
)

# Inline split when OCR merges two numbered questions on one line: "...SQL. 6. What is..."
INLINE_NEXT_QUESTION_RE = re.compile(r"(?<=[\?\.\!])\s+(?=(?:Q\.?\s*)?\d{1,3}[\.\)]\s+[A-Z])")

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
    return any(re.search(pat, lower) for pat in HEADER_NOISE_PATTERNS)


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


def _detect_section_marks(line: str) -> int | None:
    """Extract per-question marks from section instructions like '(5 x 2 = 10)' or '2 marks each'."""
    each_match = SECTION_EACH_MARKS_RE.search(line)
    if each_match:
        raw_num = each_match.group(1) or each_match.group(2)
        if raw_num and 1 <= int(raw_num) <= 50:
            return int(raw_num)

    mult_match = SECTION_MULTIPLY_MARKS_RE.search(line)
    if mult_match:
        count, per_q, total = int(mult_match.group(1)), int(mult_match.group(2)), int(mult_match.group(3))
        if count * per_q == total and 1 <= per_q <= 50:
            return per_q
    return None


def _normalize_ocr_line(line: str) -> str:
    """Normalize common OCR punctuation artifacts before splitting lines."""
    return (
        line.replace("。", ".")
        .replace("×", "x")
        .replace("：", ":")
        .replace("（", "(")
        .replace("）", ")")
        .strip()
    )


def _preprocess_paper_lines(raw_text: str) -> list[str]:
    """Break lines cleanly at inline SECTION headers and merged numbered questions."""
    processed: list[str] = []
    for raw_line in raw_text.splitlines():
        line = _normalize_ocr_line(raw_line)
        if not line:
            continue
        # Separate trailing/embedded "SECTION-B" onto its own line
        parts = re.split(r"(\b(?:SECTION|PART)[\s\-]+[A-Z0-9]\b)", line, flags=re.IGNORECASE)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            for sub in INLINE_NEXT_QUESTION_RE.split(part):
                sub = sub.strip()
                if sub:
                    processed.append(sub)
    return processed


def split_text_into_questions(raw_text: str, default_marks: int = 5) -> list[dict]:
    """Split extracted exam paper text into candidate structured questions.

    Tracks section-level mark rules (e.g., 'SECTION-A (5 x 2 = 10)') so questions
    inherit the right marks even when individual lines do not repeat '[2 Marks]'.
    """
    if not raw_text or not raw_text.strip():
        return []

    lines = _preprocess_paper_lines(raw_text)
    blocks: list[tuple[str, int]] = []
    current_lines: list[str] = []
    current_marks = default_marks

    def _flush():
        nonlocal current_lines
        if current_lines:
            blocks.append((" ".join(current_lines), current_marks))
            current_lines = []

    for line in lines:
        sec_marks = _detect_section_marks(line)
        is_section_line = bool(SECTION_HEADER_RE.match(line))

        if is_section_line or _is_noise_line(line):
            _flush()
            if sec_marks is not None:
                current_marks = sec_marks
            continue

        if sec_marks is not None and len(line.split()) <= 10:
            _flush()
            current_marks = sec_marks
            continue

        if QUESTION_START_RE.match(line):
            _flush()
            stripped_start = QUESTION_START_RE.sub("", line).strip()
            current_lines = [stripped_start] if stripped_start else []
        elif current_lines:
            current_lines.append(line)
        elif len(line.split()) >= 4:
            # Handles unnumbered single-line questions cleanly
            current_lines = [line]

    _flush()

    results: list[dict] = []
    seen_clean: set[str] = set()
    for block_text, fallback_marks in blocks:
        text, marks = _extract_marks_and_clean(block_text, default_marks=fallback_marks)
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


MAX_OCR_PAGES = 12
_ocr_engine = None


def _get_ocr_engine():
    """Lazily initialize the offline RapidOCR engine once per process."""
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr_engine = RapidOCR()
    return _ocr_engine


def _group_ocr_boxes_into_lines(ocr_result) -> str:
    """Sort OCR bounding boxes top-to-bottom and left-to-right into lines."""
    if not ocr_result:
        return ""

    items = []
    for entry in ocr_result:
        if not entry or len(entry) < 2:
            continue
        box, text = entry[0], str(entry[1]).strip()
        if not text:
            continue
        xs = [pt[0] for pt in box]
        ys = [pt[1] for pt in box]
        height = max(ys) - min(ys)
        items.append(
            {
                "x": min(xs),
                "y": (min(ys) + max(ys)) / 2.0,
                "h": max(height, 10.0),
                "text": text,
            }
        )

    items.sort(key=lambda item: (item["y"], item["x"]))

    lines: list[list[dict]] = []
    for item in items:
        placed = False
        for line in reversed(lines):
            ref_y = line[0]["y"]
            tol = max(line[0]["h"], item["h"]) * 0.65
            if abs(item["y"] - ref_y) <= tol:
                line.append(item)
                placed = True
                break
        if not placed:
            lines.append([item])

    output_lines = []
    for line in lines:
        line.sort(key=lambda it: it["x"])
        output_lines.append(" ".join(it["text"] for it in line))
    return "\n".join(output_lines)


def _extract_text_via_ocr(pdf_file) -> str:
    """Render scanned PDF pages via pypdfium2 and read text with RapidOCR."""
    import numpy as np
    import pypdfium2 as pdfium

    try:
        pdf_file.seek(0)
    except Exception:
        pass
    raw_bytes = pdf_file.read()
    if not raw_bytes:
        return ""

    ocr = _get_ocr_engine()
    doc = pdfium.PdfDocument(raw_bytes)
    try:
        page_count = min(len(doc), MAX_OCR_PAGES)
        page_texts = []
        for idx in range(page_count):
            page = doc[idx]
            try:
                bitmap = page.render(scale=2.0)
                pil_img = bitmap.to_pil().convert("RGB")
                result, _ = ocr(np.array(pil_img))
                page_texts.append(_group_ocr_boxes_into_lines(result))
            finally:
                page.close()
    finally:
        doc.close()

    return "\n".join(t for t in page_texts if t).strip()


def extract_questions_from_pdf_with_meta(
    pdf_file, default_marks: int = 5, allow_ocr: bool = True
) -> tuple[list[dict], bool]:
    """Extract questions from a digital PDF, falling back to offline OCR if scanned.

    Returns (questions, used_ocr). Raises ValueError for empty/corrupt/unreadable PDFs.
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
    used_ocr = False

    if len(full_text) < 20 and allow_ocr:
        try:
            ocr_text = _extract_text_via_ocr(pdf_file)
        except ImportError:
            ocr_text = ""
        except Exception as exc:
            raise ValueError(
                "This PDF appears to be scanned, and automatic OCR failed to read it. "
                "Try a clearer scan or paste the questions manually."
            ) from exc

        if len(ocr_text) >= 20:
            full_text = ocr_text
            used_ocr = True

    if len(full_text) < 20:
        raise ValueError(
            "No readable text was found in this PDF. It appears to be scanned or image-only. "
            "Please upload a text-based PDF or add questions manually."
        )

    questions = split_text_into_questions(full_text, default_marks=default_marks)
    if not questions:
        raise ValueError(
            "Text was found in the PDF, but no valid questions could be detected. "
            "Try numbering questions (e.g., 1. Define DBMS...) or use the Paste Question Text tab."
        )
    return questions, used_ocr


def extract_questions_from_pdf(
    pdf_file, default_marks: int = 5, allow_ocr: bool = True
) -> list[dict]:
    """Extract candidate questions from a PDF (text-based or scanned via OCR)."""
    questions, _ = extract_questions_from_pdf_with_meta(
        pdf_file, default_marks=default_marks, allow_ocr=allow_ocr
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
