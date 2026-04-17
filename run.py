"""
run.py — Main orchestrator for the Automated Book Generation System.

Usage:
    # Run the full pipeline from the input file (uses input/sample.xlsx by default)
    python run.py

    # Run all stages for an existing book_id
    python run.py --book-id <uuid>

    # Run only a specific stage for a book_id
    python run.py --book-id <uuid> --stage outline
    python run.py --book-id <uuid> --stage chapters
    python run.py --book-id <uuid> --stage compile

    # List all books in Supabase
    python run.py --list

    # Specify a custom input file
    python run.py --input path/to/myfile.xlsx
"""

import argparse
import logging
import sys

# ── Logging setup (must come before any project imports) ────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("run")

# ── Project imports ──────────────────────────────────────────────────────────
from stages.outline    import run_outline_stage
from stages.chapters   import run_chapters_stage
from stages.compile_v2 import run_compile_stage_v2
from utils             import supabase_client, notify


# ── Full pipeline ─────────────────────────────────────────────────────────────

def run_pipeline(book_id: str | None = None, input_file: str | None = None) -> None:
    """Run all three stages in sequence for one or more books."""

    try:
        # ── Stage 1: Outline ─────────────────────────────────────────────────
        logger.info("=" * 60)
        logger.info("STAGE 1 — Outline")
        logger.info("=" * 60)
        processed_book_id = run_outline_stage(book_id=book_id, input_file=input_file)

        if not processed_book_id:
            logger.error("Outline stage returned no book_id — pipeline aborted.")
            return

        # Refresh book to check gate
        book = supabase_client.get_book(processed_book_id)
        outline_status = (book.get("status_outline_notes") or "no").strip()

        if outline_status != "no_notes_needed":
            logger.warning(
                "Outline not yet approved (status='%s'). "
                "Update status_outline_notes in Supabase and re-run.",
                outline_status,
            )
            return

        # ── Stage 2: Chapters ────────────────────────────────────────────────
        logger.info("=" * 60)
        logger.info("STAGE 2 — Chapters")
        logger.info("=" * 60)
        all_chapters_done = run_chapters_stage(processed_book_id)

        if not all_chapters_done:
            logger.warning(
                "Chapter stage paused — some chapters need review. "
                "Update chapter_notes_status in Supabase and re-run."
            )
            return

        # ── Stage 3: Compile ─────────────────────────────────────────────────
        logger.info("=" * 60)
        logger.info("STAGE 3 — Compile")
        logger.info("=" * 60)
        file_url = run_compile_stage_v2(processed_book_id)

        if file_url:
            logger.info("✅ Pipeline complete! File available at: %s", file_url)
        else:
            logger.warning(
                "Compile stage paused. Update final_review_notes_status in Supabase and re-run."
            )

    except Exception as exc:
        logger.exception("Unhandled pipeline error: %s", exc)
        # Attempt to send error notification if we have a book_id
        if book_id:
            try:
                book = supabase_client.get_book(book_id)
                notify.pipeline_error(book.get("title", "Unknown"), book_id, str(exc))
            except Exception:
                pass
        sys.exit(1)


# ── CLI helpers ───────────────────────────────────────────────────────────────

def _list_books() -> None:
    books = supabase_client.get_all_books()
    if not books:
        print("No books found in Supabase.")
        return
    print(f"\n{'ID':<38}  {'Title':<40}  {'Outline Status'}")
    print("-" * 90)
    for b in books:
        print(f"{b['id']:<38}  {b['title'][:40]:<40}  {b.get('status_outline_notes','')}")
    print()


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automated Book Generation System — orchestrator"
    )
    parser.add_argument("--book-id", help="UUID of an existing book in Supabase")
    parser.add_argument("--stage",   choices=["outline", "chapters", "compile"],
                        help="Run only a specific stage")
    parser.add_argument("--input",   help="Path to input Excel/CSV file")
    parser.add_argument("--list",    action="store_true", help="List all books in Supabase")
    parser.add_argument("--force-compile", action="store_true", help="Force recompile even if already ready")
    args = parser.parse_args()

    if args.list:
        _list_books()
        return

    if args.stage:
        if not args.book_id:
            parser.error("--stage requires --book-id")
        if args.stage == "outline":
            run_outline_stage(book_id=args.book_id)
        elif args.stage == "chapters":
            run_chapters_stage(args.book_id)
        elif args.stage == "compile":
            run_compile_stage_v2(args.book_id, force=args.force_compile)
        return

    # Default: full pipeline
    run_pipeline(book_id=args.book_id, input_file=args.input)


if __name__ == "__main__":
    main()
