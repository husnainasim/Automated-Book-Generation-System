# 📚 Automated Book Generation System

A modular, AI-powered pipeline that takes a book title + editorial notes, generates an outline, writes chapters with context chaining, and compiles a final `.docx` — all gated by human-in-the-loop review at every stage.

---

## Stack

| Layer | Tool |
|---|---|
| LLM | Groq Cloud (`llama3-70b-8192`) |
| Database | Supabase (PostgreSQL) |
| Storage | Supabase Storage |
| Input | Excel (`.xlsx`) or CSV |
| Output | `.docx` (via `python-docx`) |
| Notifications | SMTP email + MS Teams webhook |
| Runtime | Python 3.11+ |

---

## Project Structure

```
book_generator/
├── run.py                    # Main orchestrator (CLI entry point)
├── config.py                 # Env var loader
├── create_sample_input.py    # One-time helper to generate sample Excel
├── supabase_schema.sql       # Paste into Supabase SQL Editor
├── requirements.txt
├── .env.example              # Copy to .env and fill in keys
├── input/
│   └── sample.xlsx           # Input file (created by create_sample_input.py)
├── output/                   # Generated .docx files land here
├── stages/
│   ├── outline.py            # Stage 1: Read input → generate outline → save to DB
│   ├── chapters.py           # Stage 2: Generate chapters with context chaining
│   └── compile.py            # Stage 3: Compile .docx → upload to Supabase Storage
└── utils/
    ├── groq_client.py        # Groq Cloud wrapper
    ├── supabase_client.py    # Supabase CRUD helpers
    └── notify.py             # SMTP + Teams notifications
```

---

## Setup (10 minutes)

### 1. Supabase

1. Go to [Supabase Dashboard](https://app.supabase.com) → **SQL Editor → New Query**
2. Paste and run `supabase_schema.sql`
3. Go to **Storage → New Bucket**, name it `book-outputs`, set it to **private**
4. Copy your **Project URL** and **anon key** from Settings → API

### 2. Groq

1. Get your key from [console.groq.com](https://console.groq.com)

### 3. Python environment

```bash
pip install -r requirements.txt
```

### 4. Environment variables

```bash
cp .env.example .env
# Edit .env with your keys
```

### 5. Create sample input

```bash
python create_sample_input.py
# → Creates input/sample.xlsx with two sample books
```

---

## Running the Pipeline

### Full pipeline (reads input/sample.xlsx)
```bash
python run.py
```

### Full pipeline with a specific input file
```bash
python run.py --input path/to/myfile.xlsx
```

### Continue an existing book (by UUID)
```bash
python run.py --book-id <uuid>
```

### Run only one stage
```bash
python run.py --book-id <uuid> --stage outline
python run.py --book-id <uuid> --stage chapters
python run.py --book-id <uuid> --stage compile
```

### List all books in Supabase
```bash
python run.py --list
```

---

## Human-in-the-Loop Workflow

The system **pauses** at three points and waits for editor review. You update a status field in Supabase to resume.

### Stage 1 — Outline Review

| Action | What to set in Supabase (`books` table) |
|---|---|
| Outline looks good, proceed | `status_outline_notes = 'no_notes_needed'` |
| I have notes, want a regen | Add notes to `notes_on_outline_after`, set `status_outline_notes = 'yes'` |
| Not ready yet | Leave `status_outline_notes = 'no'` |

Then re-run: `python run.py --book-id <uuid>`

### Stage 2 — Chapter Review

For each chapter in the `chapters` table:

| Action | What to set |
|---|---|
| Chapter approved | `chapter_notes_status = 'no_notes_needed'` |
| Wants a regen | Add notes to `chapter_notes`, set `chapter_notes_status = 'yes'` |
| Not ready | Leave `chapter_notes_status = 'no'` |

### Stage 3 — Final Review

In the `final_outputs` table:

| Action | What to set |
|---|---|
| Ready to compile | `final_review_notes_status = 'no_notes_needed'` |
| Has review notes | Add to `final_review_notes`, set `final_review_notes_status = 'yes'` |

---

## Input File Format

Excel (`.xlsx`) or CSV with these columns:

| Column | Required | Description |
|---|---|---|
| `title` | ✅ | Book title |
| `notes_on_outline_before` | ✅ | Editorial notes before outline generation |
| `notes_on_outline_after` | ❌ | Post-outline review notes (for regen) |
| `status_outline_notes` | ❌ | `yes` / `no` / `no_notes_needed` (default: `no`) |

---

## Notifications

The system sends email + Teams messages on:
- ✅ Outline ready for review
- ⏸ Waiting for outline/chapter notes
- ✅ Each chapter ready for review  
- ✅ Final draft compiled (with download URL)
- ❌ Any pipeline error

Configure via `.env` (`SMTP_*` and `TEAMS_WEBHOOK_URL`).
