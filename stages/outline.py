"""
stages/outline.py — Phase 2: Input reading + Outline generation.

Flow:
  1. Read Excel/CSV input file and locate the row for this book.
  2. Gate: skip if notes_on_outline_before is missing.
  3. Call Groq to generate the outline.
  4. Save outline to Supabase.
  5. If notes_on_outline_after exists (editor did a post-outline review),
     regenerate the outline incorporating those notes.
  6. Notify editor at the appropriate point.
"""

import os
import logging
import sys

import openpyxl

import config
from utils import groq_client, supabase_client, notify

logger = logging.getLogger(__name__)


# ── Excel / CSV reader ────────────────────────────────────────────────────────

def _read_input_file(file_path: str) -> list[dict]:
    """
    Parse an Excel (.xlsx) or CSV file into a list of dicts.
    Each row becomes one book entry.
    Expected columns (case-insensitive):
        title, notes_on_outline_before, notes_on_outline_after, status_outline_notes
    """
    ext = os.path.splitext(file_path)[1].lower()

    rows: list[dict] = []
    if ext in (".xlsx", ".xls"):
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        headers = [str(cell.value).strip().lower() if cell.value else "" for cell in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            if all(v is None for v in row):
                continue  # skip empty rows
            rows.append({headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row)})
        wb.close()
    elif ext == ".csv":
        import csv
        with open(file_path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                rows.append({k.strip().lower(): v.strip() for k, v in row.items()})
    else:
        raise ValueError(f"Unsupported input file format: {ext}")

    return rows


# ── Prompt builders ───────────────────────────────────────────────────────────

_SYSTEM_OUTLINE = (
    "You are an expert book editor and author. "
    "Your task is to create detailed, well-structured book outlines. "
    "Each outline must include: an introduction, all main chapters with short descriptions, "
    "and a conclusion. Use Markdown formatting with clear chapter headings."
)


def _build_outline_prompt(title: str, notes_before: str, notes_after: str = "") -> str:
    prompt = f"Create a comprehensive book outline for a book titled: \"{title}\".\n\n"
    if notes_before:
        prompt += f"Editorial notes to consider while creating the outline:\n{notes_before}\n\n"
    if notes_after:
        prompt += (
            "The following notes were provided AFTER reviewing the first outline draft. "
            "Incorporate them to improve and regenerate the outline:\n"
            f"{notes_after}\n\n"
        )
    prompt += (
        "Provide a detailed outline with:\n"
        "- A brief overview / synopsis\n"
        "- Chapter list with numbered headings and 2-3 sentence descriptions\n"
        "- Key themes and takeaways\n"
    )
    return prompt


# ── LLM calls ─────────────────────────────────────────────────────────────────

def _generate_outline(title: str, notes_before: str, notes_after: str = "") -> str:
    user_prompt = _build_outline_prompt(title, notes_before, notes_after)
    logger.info("Calling Groq to generate outline for '%s'…", title)
    return groq_client.chat(_SYSTEM_OUTLINE, user_prompt, temperature=0.6, max_tokens=3000)


# ── Main entry point ──────────────────────────────────────────────────────────

def run_outline_stage(book_id: str | None = None, input_file: str | None = None) -> str | None:
    """
    Execute the outline stage.

    Args:
        book_id:    If provided, operate on this existing Supabase book row.
        input_file: Path to Excel/CSV. Used only when book_id is None to create new books.

    Returns:
        The book_id of the processed book, or None if nothing was actionable.
    """
    # ── A) Operate on an existing book row (re-run scenario) ────────────────
    if book_id:
        book = supabase_client.get_book(book_id)
        return _process_book(book)

    # ── B) Read from input file and process all new/pending rows ────────────
    if not input_file:
        input_file = os.path.join(config.INPUT_DIR, "sample.xlsx")
        if not os.path.exists(input_file):
            # Try CSV fallback
            input_file = os.path.join(config.INPUT_DIR, "sample.csv")
    if not os.path.exists(input_file):
        logger.error("No input file found at %s", input_file)
        return None

    rows = _read_input_file(input_file)
    logger.info("Read %d row(s) from input file.", len(rows))

    last_id = None
    for row in rows:
        title = row.get("title", "").strip()
        if not title:
            logger.warning("Skipping row with no title.")
            continue

        notes_before = row.get("notes_on_outline_before", "")
        notes_after = row.get("notes_on_outline_after", "")
        status = row.get("status_outline_notes", "no")

        # Insert book row to Supabase (or retrieve if already exists via title lookup)
        existing = _find_book_by_title(title)
        if existing:
            book = existing
        else:
            book = supabase_client.insert_book({
                "title": title,
                "notes_on_outline_before": notes_before,
                "notes_on_outline_after": notes_after if notes_after else None,
                "status_outline_notes": status if status in ("yes", "no", "no_notes_needed") else "no",
            })
            logger.info("Created new book row: %s (%s)", title, book["id"])

        last_id = _process_book(book)

    return last_id


def _find_book_by_title(title: str) -> dict | None:
    """Return the first matching book by title, or None."""
    from utils.supabase_client import get_client
    res = get_client().table("books").select("*").eq("title", title).execute()
    return res.data[0] if res.data else None


def _process_book(book: dict) -> str:
    """Core logic: decide whether to generate / regenerate an outline."""
    book_id   = book["id"]
    title     = book["title"]
    notes_before = (book.get("notes_on_outline_before") or "").strip()
    notes_after  = (book.get("notes_on_outline_after")  or "").strip()
    status       = (book.get("status_outline_notes")    or "no").strip()
    outline_exists = bool((book.get("outline") or "").strip())

    logger.info("Processing book '%s' (id=%s), status='%s'", title, book_id, status)

    # ── Gate 1: Must have pre-notes to generate outline ───────────────────────
    if not notes_before:
        logger.warning("'%s': no notes_on_outline_before — skipping.", title)
        notify.waiting_for_outline_notes(title, book_id)
        return book_id

    # ── Gate 2: Status gating logic ──────────────────────────────────────────
    if outline_exists:
        if status == "no_notes_needed":
            logger.info("'%s': outline approved, no further notes needed.", title)
            return book_id  # chapters stage can proceed

        if status == "yes":
            # Editor wants to add notes — just notify and wait
            if not notes_after:
                logger.info("'%s': waiting for post-outline notes from editor.", title)
                notify.waiting_for_outline_notes(title, book_id)
                return book_id
            # Notes exist → regenerate outline
            logger.info("'%s': regenerating outline with post-outline notes.", title)
            new_outline = _generate_outline(title, notes_before, notes_after)
            supabase_client.update_book(book_id, {
                "outline": new_outline,
                "status_outline_notes": "no",   # reset; editor must re-approve
            })
            notify.outline_ready(title, book_id)
            logger.info("'%s': regenerated outline saved.", title)
            return book_id

        # status == "no" or empty → paused
        logger.info("'%s': status='%s' — pipeline paused; awaiting editor action.", title, status)
        notify.waiting_for_outline_notes(title, book_id)
        return book_id

    # ── First-time outline generation ────────────────────────────────────────
    outline = _generate_outline(title, notes_before)
    supabase_client.update_book(book_id, {
        "outline": outline,
        "status_outline_notes": "no",  # editor must review
    })
    notify.outline_ready(title, book_id)
    logger.info("'%s': initial outline saved to Supabase.", title)
    return book_id
