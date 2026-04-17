"""
utils/notify.py — Email (SMTP) and optional MS Teams webhook notifications.
All functions are fire-and-forget; failures print a warning but never crash the pipeline.
"""

import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import requests

import config

logger = logging.getLogger(__name__)


# ── Internal helpers ──────────────────────────────────────────────────────────

def _send_email(subject: str, body: str) -> None:
    """Send a plain-text email via SMTP TLS."""
    if not config.SMTP_USER or not config.NOTIFY_TO:
        logger.warning("SMTP not configured — skipping email notification.")
        return
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = config.SMTP_USER
        msg["To"] = config.NOTIFY_TO
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASS)
            server.sendmail(config.SMTP_USER, config.NOTIFY_TO, msg.as_string())
        logger.info("Email sent: %s", subject)
    except Exception as exc:
        logger.warning("Email notification failed: %s", exc)


def _send_teams(message: str) -> None:
    """Post a simple Adaptive Card message to an MS Teams channel webhook."""
    if not config.TEAMS_WEBHOOK_URL:
        return
    payload = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [{"type": "TextBlock", "text": message, "wrap": True}],
                },
            }
        ],
    }
    try:
        r = requests.post(config.TEAMS_WEBHOOK_URL, json=payload, timeout=10)
        r.raise_for_status()
        logger.info("Teams notification sent.")
    except Exception as exc:
        logger.warning("Teams notification failed: %s", exc)


def _notify(subject: str, body: str) -> None:
    _send_email(subject, body)
    _send_teams(f"📚 **{subject}**\n\n{body}")


# ── Public event triggers ─────────────────────────────────────────────────────

def outline_ready(book_title: str, book_id: str) -> None:
    _notify(
        subject=f"[Book Gen] Outline ready -- '{book_title}'",
        body=(
            f"The outline for '{book_title}' has been generated and saved to Supabase.\n\n"
            f"Book ID: {book_id}\n\n"
            "Please review the outline and update `status_outline_notes` in Supabase:\n"
            "  • 'no_notes_needed' → system will proceed to chapter generation\n"
            "  • 'yes'             → add notes in `notes_on_outline_after`, then set to 'no_notes_needed'\n"
        ),
    )


def waiting_for_outline_notes(book_title: str, book_id: str) -> None:
    _notify(
        subject=f"[Book Gen] Waiting for outline notes -- '{book_title}'",
        body=(
            f"The pipeline is paused for '{book_title}'.\n\n"
            f"Book ID: {book_id}\n\n"
            "Action required: set `status_outline_notes` to 'yes' or 'no_notes_needed' in Supabase."
        ),
    )


def chapter_ready(book_title: str, book_id: str, chapter_num: int) -> None:
    _notify(
        subject=f"[Book Gen] Chapter {chapter_num} ready -- '{book_title}'",
        body=(
            f"Chapter {chapter_num} of '{book_title}' has been written.\n\n"
            f"Book ID: {book_id}\n\n"
            "Please review Chapter {chapter_num} and update `chapter_notes_status` in Supabase:\n"
            "  • 'no_notes_needed' → proceed to next chapter\n"
            "  • 'yes'             → add notes in `chapter_notes`, then set status to 'no_notes_needed'\n"
        ),
    )


def waiting_for_chapter_notes(book_title: str, book_id: str, chapter_num: int) -> None:
    _notify(
        subject=f"[Book Gen] Waiting for Chapter {chapter_num} notes -- '{book_title}'",
        body=(
            f"Pipeline paused on Chapter {chapter_num} for '{book_title}'.\n\n"
            f"Book ID: {book_id}\n\n"
            "Set `chapter_notes_status` to 'yes' or 'no_notes_needed' in Supabase to continue."
        ),
    )


def final_draft_ready(book_title: str, book_id: str, file_url: str) -> None:
    _notify(
        subject=f"[Book Gen] Final draft compiled -- '{book_title}'",
        body=(
            f"'{book_title}' has been fully compiled and uploaded.\n\n"
            f"Book ID: {book_id}\n"
            f"Download: {file_url}"
        ),
    )


def pipeline_error(book_title: str, book_id: str, error: str) -> None:
    _notify(
        subject=f"[Book Gen] ERROR -- '{book_title}'",
        body=(
            f"An error occurred while processing '{book_title}'.\n\n"
            f"Book ID: {book_id}\n"
            f"Error: {error}"
        ),
    )
