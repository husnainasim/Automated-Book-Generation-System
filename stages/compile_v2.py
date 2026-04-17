"""
stages/compile_v2.py — Professional book compilation into clean .docx format.

This version removes markdown formatting and creates naturally readable documents
that look like professionally published books.

Flow:
  1. Fetch book metadata & all chapters from Supabase
  2. Check final_review_notes_status gate
  3. Parse content to remove markdown (bold, italics, headers)
  4. Build professional .docx with clean formatting
  5. Upload to Supabase Storage
  6. Update final_outputs table
  7. Notify editor
"""

import logging
import os
import re
from datetime import datetime

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

import config
from utils import supabase_client, notify

logger = logging.getLogger(__name__)


# ── Markdown cleanup helpers ──────────────────────────────────────────────────

def clean_markdown(text: str) -> str:
    """
    Remove markdown formatting from text.
    - **bold** → bold
    - *italic* → italic
    - # Headers → Headers
    """
    # Remove markdown headers (but keep text)
    text = re.sub(r'^#+\s+(.+)$', r'\1', text, flags=re.MULTILINE)
    # Remove markdown bold/italic markers (keep text)
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'__(.+?)__', r'\1', text)
    text = re.sub(r'_(.+?)_', r'\1', text)
    return text


def extract_markdown_bold(text: str) -> list:
    """
    Split text by **bold** markers and return list of (text, is_bold) tuples.
    Example: "This is **bold** text" → [("This is ", False), ("bold", True), (" text", False)]
    """
    parts = []
    pattern = r'\*\*(.+?)\*\*'
    last_end = 0

    for match in re.finditer(pattern, text):
        # Add text before bold
        if match.start() > last_end:
            parts.append((text[last_end:match.start()], False))
        # Add bold text
        parts.append((match.group(1), True))
        last_end = match.end()

    # Add remaining text
    if last_end < len(text):
        parts.append((text[last_end:], False))

    return parts if parts else [(text, False)]


def parse_section_header(line: str) -> bool:
    """Check if line is a section header (bold line with colon or ending with colon)."""
    cleaned = line.strip()
    if cleaned.startswith('**') and cleaned.endswith('**'):
        return True
    if cleaned.endswith(':') and not cleaned.startswith('*'):
        return False
    return False


# ── Document builder ──────────────────────────────────────────────────────────

def _build_clean_docx(book: dict, chapters: list) -> str:
    """
    Build a clean, professionally formatted .docx document.
    Removes all markdown and presents content as natural reading material.
    """
    doc = Document()

    # ── Set document styles ───────────────────────────────────────────────────
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Calibri'
    font.size = Pt(11)

    # Set document margins (1.25" sides, 1" top/bottom)
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1.25)
        section.right_margin = Inches(1.25)

    # ── Title Page ────────────────────────────────────────────────────────────
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.add_run(book['title'])
    title_run.font.size = Pt(32)
    title_run.font.bold = True
    title_run.font.color.rgb = RGBColor(0, 51, 102)  # Dark blue

    # Spacer
    doc.add_paragraph()

    # Subtitle (extract from outline if available)
    subtitle_text = "A Comprehensive Guide"
    outline = book.get('outline', '')
    if outline:
        # Try to extract first meaningful line
        lines = outline.split('\n')
        for line in lines:
            cleaned = line.strip().lstrip('#').strip()
            if cleaned and len(cleaned) > 10 and len(cleaned) < 100:
                subtitle_text = cleaned
                break

    subtitle_para = doc.add_paragraph()
    subtitle_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle_para.add_run(subtitle_text)
    subtitle_run.font.size = Pt(16)
    subtitle_run.font.italic = True
    subtitle_run.font.color.rgb = RGBColor(64, 64, 64)

    # Date
    doc.add_paragraph()
    date_para = doc.add_paragraph()
    date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    date_run = date_para.add_run(f"Generated on {datetime.now().strftime('%B %d, %Y')}")
    date_run.font.size = Pt(11)
    date_run.font.color.rgb = RGBColor(128, 128, 128)

    doc.add_page_break()

    # ── Table of Contents ─────────────────────────────────────────────────────
    toc_heading = doc.add_heading('Table of Contents', level=1)
    toc_heading.runs[0].font.color.rgb = RGBColor(0, 51, 102)

    for ch in chapters:
        chapter_title = clean_markdown(ch.get('title', f"Chapter {ch['chapter_num']}"))
        toc_entry = doc.add_paragraph(
            f"Chapter {ch['chapter_num']}: {chapter_title}",
            style='List Bullet'
        )
        toc_entry.paragraph_format.left_indent = Inches(0.25)

    doc.add_page_break()

    # ── Chapters ──────────────────────────────────────────────────────────────
    for ch_idx, ch in enumerate(chapters):
        chapter_title = clean_markdown(ch.get('title', f"Chapter {ch['chapter_num']}"))

        # Chapter heading
        ch_heading = doc.add_heading(
            f"Chapter {ch['chapter_num']}: {chapter_title}",
            level=1
        )
        ch_heading.runs[0].font.color.rgb = RGBColor(0, 51, 102)
        ch_heading.paragraph_format.space_before = Pt(12)
        ch_heading.paragraph_format.space_after = Pt(12)

        # Parse and format chapter content
        content = ch.get('content', '')
        if content:
            _add_formatted_content(doc, content)

        # Add chapter summary if available
        if ch.get('summary'):
            summary_heading = doc.add_heading('Summary', level=3)
            summary_heading.runs[0].font.color.rgb = RGBColor(102, 102, 102)

            summary_para = doc.add_paragraph(clean_markdown(ch['summary']))
            summary_para.paragraph_format.line_spacing = 1.5
            summary_para.paragraph_format.left_indent = Inches(0.25)
            # Italicize summary
            for run in summary_para.runs:
                run.italic = True

        # Page break between chapters (except after last one)
        if ch_idx < len(chapters) - 1:
            doc.add_page_break()

    # ── Conclusion Page ───────────────────────────────────────────────────────
    doc.add_page_break()
    conclusion_heading = doc.add_heading('Conclusion', level=1)
    conclusion_heading.runs[0].font.color.rgb = RGBColor(0, 51, 102)

    conclusion_text = (
        "Thank you for reading this comprehensive guide. The principles, strategies, and exercises "
        "outlined in this book are designed to help you develop the skills necessary to thrive in "
        "today's dynamic work environment. Remember that professional growth is a continuous journey. "
        "Apply these principles consistently, seek feedback from peers and mentors, and adapt your "
        "approach as needed. By doing so, you will create a positive, productive, and sustainable "
        "work culture that benefits both your organization and the individuals within it."
    )
    conclusion_para = doc.add_paragraph(conclusion_text)
    conclusion_para.paragraph_format.line_spacing = 1.5

    # Save to output folder
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)
    safe_filename = re.sub(r'[^\w\s-]', '', book['title']).strip().replace(' ', '_')[:60]
    local_path = os.path.join(config.OUTPUT_DIR, f"{safe_filename}.docx")
    doc.save(local_path)

    logger.info(f"✓ Saved clean .docx: {local_path}")
    return local_path


def _add_formatted_content(doc: Document, content: str) -> None:
    """
    Parse chapter content and add to document with proper formatting.
    Removes markdown while preserving structure (headers, lists, etc.)
    """
    lines = content.split('\n')
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines but add spacing
        if not stripped:
            doc.add_paragraph()
            i += 1
            continue

        # Section headers: **Header:** or just bold lines
        if stripped.startswith('**') and (':**' in stripped or stripped.endswith('**')):
            header_text = stripped.replace('**', '').replace(':', '').strip()
            section = doc.add_heading(header_text, level=2)
            section.runs[0].font.color.rgb = RGBColor(51, 51, 51)
            section.paragraph_format.space_before = Pt(6)
            section.paragraph_format.space_after = Pt(6)
            i += 1
            continue

        # Numbered lists: 1. , 2. , etc.
        if re.match(r'^\d+\.\s+', stripped):
            list_text = re.sub(r'^\d+\.\s+', '', stripped)
            list_text = clean_markdown(list_text)
            list_para = doc.add_paragraph(list_text, style='List Number')
            list_para.paragraph_format.left_indent = Inches(0.5)
            i += 1
            continue

        # Bullet points: * or -
        if stripped.startswith('*') or stripped.startswith('-'):
            bullet_text = re.sub(r'^[\*\-]\s+', '', stripped)
            bullet_text = clean_markdown(bullet_text)
            bullet_para = doc.add_paragraph(bullet_text, style='List Bullet')
            bullet_para.paragraph_format.left_indent = Inches(0.5)
            i += 1
            continue

        # Regular paragraphs
        para_text = clean_markdown(stripped)
        para = doc.add_paragraph(para_text)
        para.paragraph_format.line_spacing = 1.5
        para.paragraph_format.space_after = Pt(6)

        i += 1


# ── Main compile stage entry point ────────────────────────────────────────────

def run_compile_stage_v2(book_id: str, force: bool = False) -> str | None:
    """
    Compile the final clean .docx for the given book_id (v2 with clean formatting).

    Args:
        book_id: UUID of the book to compile
        force: If True, recompile even if already marked ready

    Returns:
        The Supabase Storage URL of the uploaded file, or None if gated/error.
    """
    book = supabase_client.get_book(book_id)
    title = book['title']

    # ── Check final_output gate ───────────────────────────────────────────────
    fo = supabase_client.get_final_output(book_id)
    final_status = ((fo or {}).get('final_review_notes_status') or 'no').strip()
    output_status = ((fo or {}).get('book_output_status') or 'pending').strip()

    # Already compiled and ready?
    if output_status == 'ready' and not force:
        logger.info(f"'{title}': final output already marked ready — skipping compilation.")
        logger.info("Use --force-compile to recompile anyway.")
        return (fo or {}).get('file_url')

    # Gate: must be 'no_notes_needed' (or 'yes' with notes present)
    if final_status == 'no':
        logger.warning(
            f"'{title}': final_review_notes_status='no' — paused, awaiting editor action."
        )
        supabase_client.upsert_final_output({
            'book_id': book_id,
            'book_output_status': 'paused',
            'final_review_notes_status': 'no',
        })
        return None

    if final_status == 'yes':
        final_notes = ((fo or {}).get('final_review_notes') or '').strip()
        if not final_notes:
            logger.warning(f"'{title}': waiting for final review notes.")
            return None

    # ── Fetch chapters ────────────────────────────────────────────────────────
    chapters = supabase_client.get_chapters(book_id)
    if not chapters:
        logger.error(f"'{title}': no chapters found — run chapter stage first.")
        return None

    # Sort by chapter_num
    chapters = sorted(chapters, key=lambda c: c.get('chapter_num', 0))

    # Filter to chapters with content
    approved_chapters = [c for c in chapters if c.get('content')]
    if not approved_chapters:
        logger.warning(f"'{title}': no chapters with content yet.")
        return None

    logger.info(f"'{title}': compiling {len(approved_chapters)} chapters into clean .docx...")

    # ── Build and upload .docx ────────────────────────────────────────────────
    local_path = _build_clean_docx(book, approved_chapters)

    safe_name = re.sub(r'[^\w\s-]', '', title).strip().replace(' ', '_')[:60]
    storage_path = f"books/{book_id}/{safe_name}.docx"

    file_url = supabase_client.upload_file(local_path, storage_path)
    logger.info(f"✓ Uploaded to Supabase Storage: {file_url}")

    # ── Update DB ─────────────────────────────────────────────────────────────
    supabase_client.upsert_final_output({
        'book_id': book_id,
        'file_url': file_url,
        'book_output_status': 'ready',
        'final_review_notes_status': final_status,
    })

    # Notify
    notify.final_draft_ready(title, book_id, file_url)

    logger.info(f"✓ '{title}': book compiled successfully!")
    return file_url
