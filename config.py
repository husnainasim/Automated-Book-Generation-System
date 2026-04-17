"""
config.py — Central configuration loader.
All modules import settings from here; never import os.environ directly.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── Groq ─────────────────────────────────────────────────────────────────────
GROQ_API_KEY: str = os.environ["GROQ_API_KEY"]
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama3-70b-8192")

# ── Supabase ──────────────────────────────────────────────────────────────────
SUPABASE_URL: str = os.environ["SUPABASE_URL"]

# Service-role key bypasses RLS -- required for server-side/backend scripts.
# NEVER expose this key to a browser client.
# Find it: Supabase Dashboard > Settings > API > service_role (secret)
SUPABASE_KEY: str = (
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or ""
)
if not SUPABASE_KEY:
    raise EnvironmentError(
        "Set SUPABASE_SERVICE_ROLE_KEY (preferred) or SUPABASE_ANON_KEY in your .env file."
    )

SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")  # kept for reference
SUPABASE_BUCKET: str = os.getenv("SUPABASE_BUCKET", "book-outputs")

# ── SMTP ──────────────────────────────────────────────────────────────────────
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER: str = os.getenv("SMTP_USER", "")
SMTP_PASS: str = os.getenv("SMTP_PASS", "")
NOTIFY_TO: str = os.getenv("NOTIFY_TO", "")

# ── Teams ─────────────────────────────────────────────────────────────────────
TEAMS_WEBHOOK_URL: str = os.getenv("TEAMS_WEBHOOK_URL", "")

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(__file__)
INPUT_DIR = os.path.join(BASE_DIR, "input")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
