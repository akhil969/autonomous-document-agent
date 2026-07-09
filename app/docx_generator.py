"""
RENDERING STEP (non-LLM).

Takes the DocumentContent and writes a polished .docx using python-docx.
Kept deliberately LLM-free: formatting a Word doc is a deterministic task,
so we don't waste a model call on it.
"""
import os
import re
import uuid
from datetime import datetime

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from app.schemas import DocumentContent
from app.config import OUTPUT_DIR

ACCENT_COLOR = RGBColor(0x1F, 0x4E, 0x79)  # deep blue


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return slug[:50] or "document"


def build_docx(content: DocumentContent, document_type: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    doc = Document()

    # --- base styling ---
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    # --- title page ---
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_p.add_run(content.title)
    run.font.size = Pt(26)
    run.font.bold = True
    run.font.color.rgb = ACCENT_COLOR

    subtitle_p = doc.add_paragraph()
    subtitle_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = subtitle_p.add_run(document_type)
    sub_run.font.size = Pt(14)
    sub_run.italic = True

    meta_p = doc.add_paragraph()
    meta_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta_run = meta_p.add_run(f"Generated {datetime.now().strftime('%B %d, %Y')} by Autonomous Agent")
    meta_run.font.size = Pt(10)
    meta_run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_page_break()

    # --- table of contents (static, since headings are known up front) ---
    toc_heading = doc.add_paragraph()
    toc_run = toc_heading.add_run("Table of Contents")
    toc_run.font.size = Pt(16)
    toc_run.font.bold = True
    toc_run.font.color.rgb = ACCENT_COLOR

    for i, section in enumerate(content.sections, start=1):
        toc_line = doc.add_paragraph(style="List Number")
        toc_line.add_run(section.heading)

    doc.add_page_break()

    # --- sections ---
    for section in content.sections:
        heading = doc.add_heading(level=1)
        heading_run = heading.add_run(section.heading)
        heading_run.font.color.rgb = ACCENT_COLOR

        if section.content:
            for para_text in section.content.split("\n"):
                if para_text.strip():
                    doc.add_paragraph(para_text.strip())

        if section.bullets:
            for bullet in section.bullets:
                doc.add_paragraph(bullet, style="List Bullet")

        doc.add_paragraph("")  # spacing

    # --- footer note ---
    doc.add_page_break()
    footer_p = doc.add_paragraph()
    footer_run = footer_p.add_run(
        "This document was generated autonomously. Review before external distribution."
    )
    footer_run.font.size = Pt(9)
    footer_run.italic = True
    footer_run.font.color.rgb = RGBColor(0x88, 0x88, 0x88)

    filename = f"{_slugify(content.title)}_{uuid.uuid4().hex[:8]}.docx"
    path = os.path.join(OUTPUT_DIR, filename)
    doc.save(path)
    return path
