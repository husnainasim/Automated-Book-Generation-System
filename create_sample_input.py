"""
create_sample_input.py — One-time helper to create input/sample.xlsx.
Run once: python create_sample_input.py
"""

import os
import openpyxl

INPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
os.makedirs(INPUT_DIR, exist_ok=True)

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Books"

# Column headers
headers = [
    "title",
    "notes_on_outline_before",
    "notes_on_outline_after",
    "status_outline_notes",
]
ws.append(headers)

# Sample book row
ws.append([
    "The Future of Artificial Intelligence",
    "Focus on practical applications, ethical implications, and economic impact. "
    "Target audience: business professionals and curious readers with no technical background. "
    "Tone: accessible, optimistic but realistic. Include real-world case studies.",
    "",          # notes_on_outline_after — blank until editor reviews
    "no",        # status_outline_notes  — pipeline will pause after generating outline
])

# Second sample
ws.append([
    "Mindful Leadership in the Modern Workplace",
    "Cover topics: emotional intelligence, remote team management, burnout prevention. "
    "7-8 chapters. Include actionable frameworks and exercises at the end of each chapter.",
    "",
    "no",
])

out_path = os.path.join(INPUT_DIR, "sample.xlsx")
wb.save(out_path)
print(f"Created: {out_path}")
