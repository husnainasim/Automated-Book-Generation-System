"""
stages/chapters.py — Phase 3: Per-chapter generation with context chaining.

Flow per chapter:
  1. Pull existing chapter row from Supabase.
  2. Gate: check chapter_notes_status.
      - 'no_notes_needed' + content exists  → skip (already done).
      - 'yes' + notes exist                 → regenerate with notes.
      - 'yes' + no notes                    → pause, notify.
      - 'no' / empty                        → pause, notify.
  3. Build context from summaries of all prior chapters.
  4. Call Groq to write the chapter.
  5. Call Groq again to summarise the chapter (for future context).
  6. Upsert both content and summary to Supabase.
  7. Notify editor that chapter is ready for review.
"""

import logging
import re

from utils import groq_client, supabase_client, notify

logger = logging.getLogger(__name__)


# ── Prompt system message ─────────────────────────────────────────────────────

_SYSTEM_WRITER = (
    "You are a professional book author. "
    "You write engaging, well-structured chapters that are consistent with the book's outline and tone. "
    "Each chapter should flow naturally from the previous ones and progress the narrative or argument. "
    "Write in a clear, compelling style appropriate for the book's subject matter."
)

_SYSTEM_SUMMARISER = (
    "You are an expert book editor. Summarise the given chapter in 3-5 sentences, "
    "capturing the key events, arguments, or ideas introduced. "
    "The summary will be used as context for writing subsequent chapters."
)


# ── Helper: extract chapter list from outline ─────────────────────────────────

def _parse_chapter_list(outline: str) -> list[dict]:
    """
    Extract numbered chapter titles from a Markdown outline.
    Returns list of dicts: [{"num": 1, "title": "..."}, ...]
    Falls back to splitting by 'Chapter N' if no Markdown headers found.
    """
    chapters = []

    # Match patterns like:  "## Chapter 1: Title" or "1. Title" or "Chapter 1 — Title"
    patterns = [
        r"(?:#+\s+)?(?:Chapter\s+)?(\d+)[.:)\-–—]\s*(.+)",
        r"^\s*(\d+)\.\s+(.+)",
    ]
    for line in outline.splitlines():
        for pat in patterns:
            m = re.match(pat, line.strip(), re.IGNORECASE)
            if m:
                num  = int(m.group(1))
                title = m.group(2).strip()
                # Avoid duplicates
                if not any(c["num"] == num for c in chapters):
                    chapters.append({"num": num, "title": title})
                break

    if not chapters:
        # Fallback: treat each non-empty line as a chapter
        for i, line in enumerate(outline.splitlines(), start=1):
            line = line.strip()
            if line:
                chapters.append({"num": i, "title": line})

    return sorted(chapters, key=lambda c: c["num"])


# ── Context builder ───────────────────────────────────────────────────────────

def _build_context(book_id: str, up_to_chapter: int) -> str:
    """Concatenate summaries of chapters 1...(up_to_chapter-1)."""
    chapters = supabase_client.get_chapters(book_id)
    prior = [c for c in chapters if c["chapter_num"] < up_to_chapter and c.get("summary")]
    if not prior:
        return ""
    parts = [f"Chapter {c['chapter_num']} — {c.get('title','')}: {c['summary']}" for c in prior]
    return "Summary of previous chapters:\n" + "\n".join(parts)


# ── LLM calls ─────────────────────────────────────────────────────────────────

def _write_chapter(
    book_title: str,
    outline: str,
    chapter_num: int,
    chapter_title: str,
    context: str,
    notes: str = "",
) -> str:
    prompt = f'Write Chapter {chapter_num} of the book titled "{book_title}".\n\n'
    prompt += f"Chapter title: {chapter_title}\n\n"
    if context:
        prompt += f"{context}\n\n"
    prompt += f"Full book outline for reference:\n{outline}\n\n"
    if notes:
        prompt += (
            f"The editor has provided the following notes to improve this chapter — "
            f"incorporate them fully:\n{notes}\n\n"
        )
    prompt += (
        "Write a complete, engaging chapter (800-1500 words). "
        "Use appropriate section headings where needed. "
        "Ensure continuity with the preceding chapters."
    )
    return groq_client.chat(_SYSTEM_WRITER, prompt, temperature=0.7, max_tokens=4096)


def _summarise_chapter(chapter_title: str, content: str) -> str:
    prompt = f"Chapter title: {chapter_title}\n\nChapter content:\n{content}\n\nProvide a concise 3-5 sentence summary."
    return groq_client.chat(_SYSTEM_SUMMARISER, prompt, temperature=0.3, max_tokens=512)


# ── Per-chapter gate logic ────────────────────────────────────────────────────

def _process_chapter(book: dict, chapter_info: dict) -> bool:
    """
    Process one chapter. Returns True if the chapter content was (re)generated.
    """
    book_id      = book["id"]
    book_title   = book["title"]
    outline      = book["outline"]
    chapter_num  = chapter_info["num"]
    chapter_title = chapter_info["title"]

    row = supabase_client.get_chapter(book_id, chapter_num)

    content_exists     = bool((row or {}).get("content", "").strip())
    chapter_notes_status = ((row or {}).get("chapter_notes_status") or "no").strip()
    chapter_notes        = ((row or {}).get("chapter_notes") or "").strip()

    logger.info(
        "Book '%s' Chapter %d — status='%s', has_content=%s",
        book_title, chapter_num, chapter_notes_status, content_exists,
    )

    # Already done and approved → skip
    if content_exists and chapter_notes_status == "no_notes_needed":
        logger.info("Chapter %d already approved — skipping.", chapter_num)
        return True

    # Editor wants to add notes but hasn't yet → pause
    if chapter_notes_status == "yes" and not chapter_notes:
        logger.info("Chapter %d: waiting for editor notes.", chapter_num)
        notify.waiting_for_chapter_notes(book_title, book_id, chapter_num)
        return False

    # paused (status 'no' or empty) → pause
    if not content_exists and chapter_notes_status == "no":
        pass  # will generate for first time; then notify editor

    # Regen with notes if applicable
    is_regen = bool(content_exists and chapter_notes)
    use_notes = chapter_notes if is_regen else ""

    context = _build_context(book_id, chapter_num)
    content = _write_chapter(book_title, outline, chapter_num, chapter_title, context, use_notes)
    summary = _summarise_chapter(chapter_title, content)

    supabase_client.upsert_chapter({
        "book_id":       book_id,
        "chapter_num":   chapter_num,
        "title":         chapter_title,
        "content":       content,
        "summary":       summary,
        "chapter_notes_status": "no",  # reset; editor must review
    })

    notify.chapter_ready(book_title, book_id, chapter_num)
    logger.info("Chapter %d written and saved (%d chars).", chapter_num, len(content))
    return True


# ── Main entry point ──────────────────────────────────────────────────────────

def run_chapters_stage(book_id: str) -> bool:
    """
    Generate all chapters for the given book_id.

    Returns:
        True  — all chapters generated / approved.
        False — pipeline paused on at least one chapter.
    """
    book = supabase_client.get_book(book_id)
    title  = book["title"]
    status = (book.get("status_outline_notes") or "no").strip()
    outline = (book.get("outline") or "").strip()

    # Outline must be approved before we start chapters
    if status != "no_notes_needed":
        logger.warning("'%s': outline not yet approved (status='%s'), skipping chapters.", title, status)
        return False

    if not outline:
        logger.error("'%s': no outline found — run outline stage first.", title)
        return False

    chapters_info = _parse_chapter_list(outline)
    if not chapters_info:
        logger.error("'%s': could not parse any chapters from the outline.", title)
        return False

    logger.info("'%s': found %d chapter(s) in outline.", title, len(chapters_info))

    all_done = True
    for chapter_info in chapters_info:
        done = _process_chapter(book, chapter_info)
        if not done:
            all_done = False
            # Don't break — attempt subsequent chapters that may be independent
            # (though typically you'd want sequential gating; remove the break below
            #  if you want strict sequential: uncomment the line below)
            # break

    return all_done
