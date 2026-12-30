"""ReportLab PDF export for generated university question papers."""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .generator import summarize_paper
from .models import GeneratedPaper


def _draw_page_footer(canvas, doc):
    """Draw a clean page number at the bottom center of each page."""
    canvas.saveState()
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor("#475569"))
    page_label = f"Page {doc.page}"
    canvas.drawCentredString(A4[0] / 2.0, 1.15 * cm, page_label)
    canvas.restoreState()


def _format_duration(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours} Hr {mins} Min"
    if hours:
        return f"{hours} Hour" if hours == 1 else f"{hours} Hours"
    return f"{mins} Minutes"


def build_question_paper_pdf(paper: GeneratedPaper) -> bytes:
    """Render a formatted, printable A4 university question paper PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.8 * cm,
        title=paper.title,
        author="Automated University Question Paper Generation System",
    )

    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle(
        "ExamHeading",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=19,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "ExamSub",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "ExamMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#0F172A"),
    )
    meta_right = ParagraphStyle(
        "ExamMetaRight",
        parent=meta_style,
        alignment=TA_RIGHT,
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=colors.HexColor("#1E3A5F"),
        spaceBefore=12,
        spaceAfter=6,
    )
    q_style = ParagraphStyle(
        "QuestionBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#0F172A"),
    )
    marks_style = ParagraphStyle(
        "QuestionMarks",
        parent=q_style,
        fontName="Helvetica-Bold",
        alignment=TA_RIGHT,
    )

    story = [
        Paragraph("UNIVERSITY EXAMINATION", sub_style),
        Paragraph(escape(paper.title), heading_style),
        Paragraph(
            f"{escape(paper.subject.code)} — {escape(paper.subject.name)}",
            sub_style,
        ),
        Spacer(1, 0.25 * cm),
    ]

    date_str = paper.exam_date.strftime("%d %b %Y") if paper.exam_date else "Date: ___________"
    meta_table = Table(
        [
            [
                Paragraph(f"<b>Time:</b> {escape(_format_duration(paper.duration_minutes))}", meta_style),
                Paragraph(f"<b>{escape(date_str)}</b>", ParagraphStyle("C", parent=meta_style, alignment=TA_CENTER)),
                Paragraph(f"<b>Maximum Marks:</b> {paper.total_marks}", meta_right),
            ]
        ],
        colWidths=[5.8 * cm, 5.8 * cm, 5.8 * cm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_table)
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#1E3A5F")))
    story.append(Spacer(1, 0.2 * cm))
    story.append(
        Paragraph(
            "<i>Instructions: Answer all questions. Figures to the right indicate full marks.</i>",
            meta_style,
        )
    )

    summary = summarize_paper(paper)
    for sec in summary["sections"]:
        count = len(sec["items"])
        header_text = (
            f"{escape(sec['name']).upper()} — Answer all questions "
            f"({count} &times; {sec['marks_each']} = {sec['total_marks']} Marks)"
        )
        story.append(Paragraph(header_text, section_style))

        rows = []
        for entry in sec["items"]:
            q_html = f"<b>{entry.question_order}.</b> {escape(entry.question.question_text)}"
            rows.append(
                [
                    Paragraph(q_html, q_style),
                    Paragraph(f"[{entry.marks}]", marks_style),
                ]
            )

        sec_table = Table(rows, colWidths=[15.4 * cm, 2.0 * cm], repeatRows=0)
        sec_table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.35, colors.HexColor("#CBD5E1")),
                ]
            )
        )
        story.append(sec_table)

    story.append(Spacer(1, 0.6 * cm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1")))
    story.append(Spacer(1, 0.15 * cm))
    story.append(
        Paragraph(
            "*** End of Question Paper ***",
            ParagraphStyle("EndLine", parent=meta_style, alignment=TA_CENTER, textColor=colors.HexColor("#475569")),
        )
    )

    doc.build(story, onFirstPage=_draw_page_footer, onLaterPages=_draw_page_footer)
    return buffer.getvalue()
