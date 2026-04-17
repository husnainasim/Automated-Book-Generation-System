"""
stages/compile.py — Phase 4: Final compilation into .docx + Supabase Storage upload.

Flow:
  1. Check final_review_notes_status gate.
  2. Pull all approved chapters from Supabase (ordered by chapter_num).
  3. Build a .docx document using python-docx.
  4. Save to output/ folder.
  5. Upload to Supabase Storage.
  6. Update final_outputs table with URL and status = 'ready'.
  7. Notify editor.
"""

import logging
import os
import re

from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

import config
from utils import supabase_client, notify

logger = logging.getLogger(__name__)


# ── Document builder ──────────────────────────────────────────────────────────

def _sanitize_filename(title: str) -> str:
    """Turn a book title into a safe filename."""
    return re.sub(r"[^\w\s-]", "", title).strip().replace(" ", "_")[:60]


def _build_docx(book: dict, chapters: list[dict]) -> str:
    """
    Build a formatted .docx file and return its local path.
    """
    doc = Document()

    # ── Styles ────────────────────────────────────────────────────────────────
    style = doc.styles["Normal"]
    font  = style.font
    font.name = "Times New Roman"
    font.size = Pt(12)

    # ── Title page ────────────────────────────────────────────────────────────
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run(book["title"])
    run.bold = True
    run.font.size = Pt(28)
    run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)

    doc.add_paragraph()  # spacer

    # Subtitle / blurb from outline (first non-empty line that isn't a heading)
    outline_lines = (book.get("outline") or "").splitlines()
    blurb = next(
        (l.strip().lstrip("#").strip() for l in outline_lines if l.strip() and not l.strip().startswith("#")),
        "",
    )
    if blurb:
        blurb_para = doc.add_paragraph(blurb)
        blurb_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        blurb_para.runs[0].italic = True

    doc.add_page_break()

    # ── Table of Contents (simple) ────────────────────────────────────────────
    toc_heading = doc.add_heading("Table of Contents", level=1)
    toc_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for ch in chapters:
        toc_line = doc.add_paragraph(
            f"Chapter {ch['chapter_num']}: {ch.get('title', '')}",
            style="List Bullet",
        )
    doc.add_page_break()

    # ── Chapters ──────────────────────────────────────────────────────────────
    for ch in chapters:
        ch_heading = doc.add_heading(
            f"Chapter {ch['chapter_num']}: {ch.get('title', '')}",
            level=1,
        )
        ch_heading.runs[0].font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)

        content = (ch.get("content") or "").strip()
        # Split on double newlines to create paragraphs; single newlines stay in same paragraph
        for block in re.split(r"\n{2,}", content):
            block = block.strip()
            if not block:
                continue
            # Detect Markdown headers inside chapter content
            if block.startswith("## "):
                doc.add_heading(block.lstrip("# ").strip(), level=2)
            elif block.startswith("### "):
                doc.add_heading(block.lstrip("# ").strip(), level=3)
            else:
                doc.add_paragraph(block)

        doc.add_page_break()

    # ── Save ──────────────────────────────────────────────────────────────────
    safe_name = _sanitize_filename(book["title"])
    local_path = os.path.join(config.OUTPUT_DIR, f"{safe_name}.docx")
    doc.save(local_path)
    logger.info("Saved .docx to %s", local_path)
    return local_path


# ── Main entry point ──────────────────────────────────────────────────────────

def run_compile_stage(book_id: str) -> str | None:
    """
    Compile the final .docx for the given book_id.

    Returns:
        The Supabase Storage URL of the uploaded file, or None if gated/error.
    """
    book = supabase_client.get_book(book_id)
    title = book["title"]

    # ── Check final_output gate ───────────────────────────────────────────────
    fo = supabase_client.get_final_output(book_id)
    final_status  = ((fo or {}).get("final_review_notes_status") or "no").strip()
    output_status = ((fo or {}).get("book_output_status")        or "pending").strip()

    # Already compiled and ready?
    if output_status == "ready":
        logger.info("'%s': final output already marked ready — skipping compilation.", title)
        return (fo or {}).get("file_url")

    # Gate: must be 'no_notes_needed' (or 'yes' with notes present)
    if final_status == "no":
        logger.warning("'%s': final_review_notes_status='no' — paused, awaiting editor action.", title)
        supabase_client.upsert_final_output({
            "book_id": book_id,
            "book_output_status": "paused",
            "final_review_notes_status": "no",
        })
        return None

    if final_status == "yes":
        final_notes = ((fo or {}).get("final_review_notes") or "").strip()
        if not final_notes:
            logger.warning("'%s': waiting for final review notes.", title)
            return None
        # Notes exist — proceed to compile (notes are just informational at this stage)

    # ── Fetch chapters ────────────────────────────────────────────────────────
    chapters = supabase_client.get_chapters(book_id)
    if not chapters:
        logger.error("'%s': no chapters found — run chapter stage first.", title)
        return None

    approved_chapters = [
        c for c in chapters
        if c.get("content") and c.get("chapter_notes_status") == "no_notes_needed"
    ]

    if not approved_chapters:
        logger.warning(
            "'%s': no approved chapters yet (need chapter_notes_status='no_notes_needed').", title
        )
        # Fall back to all chapters with content if none are formally approved
        approved_chapters = [c for c in chapters if c.get("content")]
        if not approved_chapters:
            return None
        logger.info("Using %d chapter(s) with content (not all formally approved).", len(approved_chapters))

    # ── Build and upload .docx ────────────────────────────────────────────────
    local_path = _build_docx(book, approved_chapters)
    safe_name  = _sanitize_filename(title)
    storage_path = f"books/{book_id}/{safe_name}.docx"
    file_url = supabase_client.upload_file(local_path, storage_path)

    # ── Update DB ─────────────────────────────────────────────────────────────
    supabase_client.upsert_final_output({
        "book_id":     book_id,
        "file_url":    file_url,
        "book_output_status": "ready",
        "final_review_notes_status": final_status,
    })

    notify.final_draft_ready(title, book_id, file_url)
    logger.info("'%s': .docx uploaded to %s", title, file_url)
    return file_url
