"""
utils/supabase_client.py — Supabase singleton + helper CRUD operations.
"""

from supabase import create_client, Client
import config

_client: Client = create_client(config.SUPABASE_URL, config.SUPABASE_KEY)


def get_client() -> Client:
    """Return the shared Supabase client."""
    return _client


# ── books ─────────────────────────────────────────────────────────────────────

def get_book(book_id: str) -> dict:
    """Fetch a single book row by primary key."""
    res = _client.table("books").select("*").eq("id", book_id).single().execute()
    return res.data


def update_book(book_id: str, fields: dict) -> dict:
    """Patch arbitrary columns on the books table."""
    res = _client.table("books").update(fields).eq("id", book_id).execute()
    return res.data


def insert_book(fields: dict) -> dict:
    """Insert a new row into books and return it."""
    res = _client.table("books").insert(fields).execute()
    return res.data[0]


def get_all_books() -> list:
    """Return all book rows (for diagnostic listing)."""
    res = _client.table("books").select("*").order("created_at").execute()
    return res.data


# ── chapters ──────────────────────────────────────────────────────────────────

def get_chapters(book_id: str) -> list[dict]:
    """Return all chapters for a book, ordered by chapter_num."""
    res = (
        _client.table("chapters")
        .select("*")
        .eq("book_id", book_id)
        .order("chapter_num")
        .execute()
    )
    return res.data


def get_chapter(book_id: str, chapter_num: int) -> dict | None:
    """Return a single chapter or None if it doesn't exist."""
    res = (
        _client.table("chapters")
        .select("*")
        .eq("book_id", book_id)
        .eq("chapter_num", chapter_num)
        .execute()
    )
    return res.data[0] if res.data else None


def upsert_chapter(fields: dict) -> dict:
    """Insert or update a chapter row (unique on book_id + chapter_num)."""
    res = _client.table("chapters").upsert(fields, on_conflict="book_id,chapter_num").execute()
    return res.data[0]


def update_chapter(book_id: str, chapter_num: int, fields: dict) -> dict:
    """Patch columns on a specific chapter."""
    res = (
        _client.table("chapters")
        .update(fields)
        .eq("book_id", book_id)
        .eq("chapter_num", chapter_num)
        .execute()
    )
    return res.data


# ── final_outputs ─────────────────────────────────────────────────────────────

def get_final_output(book_id: str) -> dict | None:
    """Return the final_output row for a book or None."""
    res = (
        _client.table("final_outputs")
        .select("*")
        .eq("book_id", book_id)
        .execute()
    )
    return res.data[0] if res.data else None


def upsert_final_output(fields: dict) -> dict:
    """
    Insert or update the final_output record for a book.
    Uses SELECT → INSERT or UPDATE to avoid relying on a UNIQUE constraint.
    """
    book_id = fields["book_id"]
    existing = get_final_output(book_id)
    if existing:
        res = (
            _client.table("final_outputs")
            .update(fields)
            .eq("book_id", book_id)
            .execute()
        )
        return res.data[0]
    else:
        res = _client.table("final_outputs").insert(fields).execute()
        return res.data[0]


# ── storage ───────────────────────────────────────────────────────────────────

def upload_file(local_path: str, storage_path: str) -> str:
    """
    Upload a local file to Supabase Storage.

    Args:
        local_path:   Absolute path on disk.
        storage_path: Destination path inside the bucket (e.g. 'books/uuid/book.docx').

    Returns:
        The public/signed URL of the uploaded file.
    """
    with open(local_path, "rb") as fh:
        _client.storage.from_(config.SUPABASE_BUCKET).upload(
            path=storage_path,
            file=fh,
            file_options={"content-type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
        )
    # Build the storage URL from the project URL
    url = f"{config.SUPABASE_URL}/storage/v1/object/public/{config.SUPABASE_BUCKET}/{storage_path}"
    return url
