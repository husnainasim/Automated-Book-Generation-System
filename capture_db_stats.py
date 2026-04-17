"""
capture_db_stats.py — Get database statistics for documentation

This script queries your Supabase database and shows you stats to include
in your submission documentation.

Usage:
    python capture_db_stats.py
"""

import logging
from utils import supabase_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("db_stats")


def capture_database_stats():
    """Get and display database statistics."""
    
    print("\n" + "="*80)
    print("DATABASE STATISTICS")
    print("="*80 + "\n")
    
    # Get all books
    books = supabase_client.get_all_books()
    
    if not books:
        print("❌ No books found in database")
        return
    
    print(f"📚 BOOKS ({len(books)} total)")
    print("-" * 80)
    print(f"{'ID':<38}  {'Title':<35}  {'Outline Status'}")
    print("-" * 80)
    
    for book in books:
        book_id = book['id']
        title = book['title'][:35]
        status = book.get('status_outline_notes', 'N/A')
        print(f"{book_id}  {title:<35}  {status}")
    
    # For each book, get chapter and output stats
    print("\n" + "="*80)
    print("DETAILED BREAKDOWN BY BOOK")
    print("="*80 + "\n")
    
    total_chapters = 0
    total_compiled = 0
    
    for book in books:
        book_id = book['id']
        title = book['title']
        
        # Get chapters
        chapters = supabase_client.get_chapters(book_id)
        chapters_with_content = [c for c in chapters if c.get('content')]
        
        # Get final output
        final_output = supabase_client.get_final_output(book_id)
        
        total_chapters += len(chapters_with_content)
        if final_output and final_output.get('book_output_status') == 'ready':
            total_compiled += 1
        
        print(f"\n📖 {title}")
        print("-" * 80)
        print(f"  Book ID: {book_id}")
        print(f"  Outline Status: {book.get('status_outline_notes', 'N/A')}")
        print(f"  Total Chapters: {len(chapters)} | With Content: {len(chapters_with_content)}")
        
        if chapters_with_content:
            total_content_chars = sum(len(c.get('content', '')) for c in chapters_with_content)
            total_summary_chars = sum(len(c.get('summary', '')) for c in chapters_with_content)
            print(f"  Content Size: {total_content_chars:,} characters")
            print(f"  Summary Size: {total_summary_chars:,} characters")
        
        if final_output:
            output_status = final_output.get('book_output_status', 'N/A')
            file_url = final_output.get('file_url', 'Not yet uploaded')
            print(f"  Output Status: {output_status}")
            if output_status == 'ready':
                print(f"  File URL: {file_url[:70]}...")
        else:
            print(f"  Output Status: Not started")
    
    # Summary statistics
    print("\n" + "="*80)
    print("SUMMARY STATISTICS")
    print("="*80)
    print(f"  Total Books: {len(books)}")
    print(f"  Total Chapters Generated: {total_chapters}")
    print(f"  Books Compiled: {total_compiled}")
    print(f"  Compilation Rate: {(total_compiled/len(books)*100 if books else 0):.1f}%")
    print("="*80 + "\n")
    
    # Generate markdown table for documentation
    print("\n📋 MARKDOWN TABLE (for documentation):\n")
    print("| Book Title | Chapters | Outline Status | Output Status |")
    print("|---|---|---|---|")
    
    for book in books:
        book_id = book['id']
        title = book['title']
        chapters = supabase_client.get_chapters(book_id)
        outline_status = book.get('status_outline_notes', 'N/A')
        
        final_output = supabase_client.get_final_output(book_id)
        output_status = (final_output.get('book_output_status', 'N/A') 
                        if final_output else 'Pending')
        
        print(f"| {title[:40]} | {len(chapters)} | {outline_status} | {output_status} |")
    
    print()


if __name__ == "__main__":
    print("\nFetching database statistics...\n")
    try:
        capture_database_stats()
        print("✅ Database statistics captured successfully!")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
