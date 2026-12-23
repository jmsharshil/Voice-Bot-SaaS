"""
Resume PDF Generator
====================
Renders structured candidate resume JSON into a clean, ATS-friendly A4 PDF
using ReportLab Platypus.
"""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _esc(val) -> str:
    return escape(str(val or "").strip())


def _parse_hex_color(hex_str: str, fallback: str = "#1e3a8a") -> colors.Color:
    try:
        cleaned = str(hex_str or "").strip()
        if cleaned.startswith("#") and len(cleaned) in (4, 7):
            return colors.HexColor(cleaned)
    except Exception:
        pass
    return colors.HexColor(fallback)


def generate_resume_pdf(
    resume_data: dict,
    accent_color: str = "#1e3a8a",
    template_style: str = "modern",
) -> bytes:
    """
    Generates an A4 Resume PDF in memory and returns raw PDF bytes.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Resume - {resume_data.get('full_name') or 'Candidate'}",
    )

    accent = _parse_hex_color(accent_color)
    if template_style == "classic":
        accent = colors.HexColor("#111827")

    dark_text = colors.HexColor("#111827")
    muted_text = colors.HexColor("#4b5563")
    rule_color = colors.HexColor("#d1d5db")

    base_styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        "ResumeName",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=accent,
        spaceAfter=2,
    )
    headline_style = ParagraphStyle(
        "ResumeHeadline",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        textColor=muted_text,
        spaceAfter=4,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=muted_text,
        spaceAfter=6,
    )
    section_style = ParagraphStyle(
        "ResumeSection",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=accent,
        spaceBefore=8,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=dark_text,
        spaceAfter=3,
    )
    item_title_style = ParagraphStyle(
        "ResumeItemTitle",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13.5,
        textColor=dark_text,
    )
    item_right_style = ParagraphStyle(
        "ResumeItemRight",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=muted_text,
        alignment=TA_RIGHT,
    )
    item_sub_style = ParagraphStyle(
        "ResumeItemSub",
        parent=base_styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=9.2,
        leading=12.5,
        textColor=muted_text,
        spaceAfter=2,
    )
    bullet_style = ParagraphStyle(
        "ResumeBullet",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=13,
        leftIndent=10,
        firstLineIndent=-8,
        textColor=dark_text,
        spaceAfter=1.5,
    )

    story = []
    avail_width = doc.width

    # ── HEADER ───────────────────────────────────────────────────────────────
    full_name = _esc(resume_data.get("full_name") or "Candidate Resume")
    story.append(Paragraph(full_name, name_style))

    headline = _esc(resume_data.get("headline"))
    if headline:
        story.append(Paragraph(headline, headline_style))

    contact_parts = []
    for key in ("phone", "email", "location", "linkedin", "portfolio"):
        val = _esc(resume_data.get(key))
        if val:
            contact_parts.append(val)
    if contact_parts:
        story.append(Paragraph("  |  ".join(contact_parts), contact_style))

    story.append(HRFlowable(width="100%", thickness=1.5, color=accent, spaceAfter=6))

    def add_section_header(title: str):
        story.append(Paragraph(_esc(title.upper()), section_style))
        story.append(HRFlowable(width="100%", thickness=0.6, color=rule_color, spaceAfter=5))

    def add_two_col_row(left_text: str, right_text: str):
        if right_text:
            tbl = Table(
                [[Paragraph(left_text, item_title_style), Paragraph(right_text, item_right_style)]],
                colWidths=[avail_width * 0.72, avail_width * 0.28],
            )
            tbl.setStyle(TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story.append(tbl)
        else:
            story.append(Paragraph(left_text, item_title_style))

    # ── SUMMARY ──────────────────────────────────────────────────────────────
    summary = _esc(resume_data.get("summary"))
    if summary:
        add_section_header("Professional Summary")
        story.append(Paragraph(summary, body_style))

    # ── EXPERIENCE ───────────────────────────────────────────────────────────
    experience = resume_data.get("experience") or []
    if experience:
        add_section_header("Work Experience")
        for exp in experience:
            role = _esc(exp.get("role") or "Role")
            duration = _esc(exp.get("duration"))
            add_two_col_row(role, duration)

            company_parts = [p for p in (_esc(exp.get("company")), _esc(exp.get("location"))) if p]
            if company_parts:
                story.append(Paragraph(" — ".join(company_parts), item_sub_style))

            for hl in exp.get("highlights") or []:
                hl_clean = _esc(hl)
                if hl_clean:
                    story.append(Paragraph(f"•  {hl_clean}", bullet_style))
            story.append(Spacer(1, 4))

    # ── EDUCATION ────────────────────────────────────────────────────────────
    education = resume_data.get("education") or []
    if education:
        add_section_header("Education")
        for edu in education:
            degree = _esc(edu.get("degree") or "Degree")
            year = _esc(edu.get("year"))
            add_two_col_row(degree, year)

            inst_parts = [p for p in (_esc(edu.get("institution")), _esc(edu.get("grade"))) if p]
            if inst_parts:
                story.append(Paragraph(" | ".join(inst_parts), item_sub_style))
            story.append(Spacer(1, 3))

    # ── SKILLS ───────────────────────────────────────────────────────────────
    skills = [_esc(s) for s in (resume_data.get("skills") or []) if _esc(s)]
    if skills:
        add_section_header("Skills")
        story.append(Paragraph(", ".join(skills), body_style))

    # ── PROJECTS ─────────────────────────────────────────────────────────────
    projects = resume_data.get("projects") or []
    if projects:
        add_section_header("Projects")
        for proj in projects:
            pname = _esc(proj.get("name") or "Project")
            tech = _esc(proj.get("technologies"))
            add_two_col_row(pname, tech)
            desc = _esc(proj.get("description"))
            if desc:
                story.append(Paragraph(desc, body_style))
            story.append(Spacer(1, 3))

    # ── CERTIFICATIONS ───────────────────────────────────────────────────────
    certs = [_esc(c) for c in (resume_data.get("certifications") or []) if _esc(c)]
    if certs:
        add_section_header("Certifications")
        for cert in certs:
            story.append(Paragraph(f"•  {cert}", bullet_style))

    # ── LANGUAGES ────────────────────────────────────────────────────────────
    langs = [_esc(l) for l in (resume_data.get("languages") or []) if _esc(l)]
    if langs:
        add_section_header("Languages")
        story.append(Paragraph(", ".join(langs), body_style))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
