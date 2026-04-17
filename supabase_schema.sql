-- ============================================================
-- Book Generation System — Supabase Schema
-- Run this in: Supabase Dashboard > SQL Editor > New Query
-- ============================================================

-- 1. BOOKS table (one row per book project)
CREATE TABLE books (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    title TEXT NOT NULL,
    notes_on_outline_before TEXT,           -- editor notes BEFORE outline is generated
    outline TEXT,                           -- LLM-generated outline
    notes_on_outline_after TEXT,            -- editor notes AFTER outline (for regen)
    status_outline_notes TEXT DEFAULT 'no'  -- 'yes' | 'no' | 'no_notes_needed'
        CHECK (status_outline_notes IN ('yes', 'no', 'no_notes_needed')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. CHAPTERS table (one row per chapter)
CREATE TABLE chapters (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    book_id UUID REFERENCES books(id) ON DELETE CASCADE NOT NULL,
    chapter_num INTEGER NOT NULL,
    title TEXT,
    content TEXT,
    summary TEXT,                           -- stored summary for context chaining
    chapter_notes TEXT,                     -- editor notes for this chapter
    chapter_notes_status TEXT DEFAULT 'no'  -- 'yes' | 'no' | 'no_notes_needed'
        CHECK (chapter_notes_status IN ('yes', 'no', 'no_notes_needed')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (book_id, chapter_num)           -- prevent duplicate chapter numbers
);

-- 3. FINAL_OUTPUTS table (one row per compiled output)
CREATE TABLE final_outputs (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    book_id UUID REFERENCES books(id) ON DELETE CASCADE NOT NULL,
    file_url TEXT,                                  -- Supabase Storage URL
    book_output_status TEXT DEFAULT 'pending'       -- 'pending' | 'ready' | 'paused'
        CHECK (book_output_status IN ('pending', 'ready', 'paused')),
    final_review_notes_status TEXT DEFAULT 'no'     -- 'yes' | 'no' | 'no_notes_needed'
        CHECK (final_review_notes_status IN ('yes', 'no', 'no_notes_needed')),
    final_review_notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (book_id)
);

-- ============================================================
-- Auto-update updated_at on books table
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER books_updated_at
    BEFORE UPDATE ON books
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ============================================================
-- Storage bucket for final output files
-- Run this separately OR create via Supabase Dashboard > Storage
-- ============================================================
-- INSERT INTO storage.buckets (id, name, public)
-- VALUES ('book-outputs', 'book-outputs', false);
