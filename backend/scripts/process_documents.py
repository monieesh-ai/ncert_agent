"""
NCERT Document Processing Script
Processes NCERT PDF books and adds them to the vector database
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from services.document_processor import DocumentProcessor
from core.config import settings

def main():
    print("=" * 60)
    print("NCERT Document Processor")
    print("=" * 60)
    
    docs_path = settings.NCERT_DOCS_PATH
    
    if not os.path.exists(docs_path):
        print(f"❌ Documents directory not found: {docs_path}")
        print(f"Creating directory: {docs_path}")
        os.makedirs(docs_path, exist_ok=True)
        print(f"\nPlease place NCERT PDF files in: {docs_path}")
        print("Folder structure: class1/subject/book.pdf")
        return
    
    # Check if there are class folders
    class_folders = [f for f in os.listdir(docs_path) 
                     if os.path.isdir(os.path.join(docs_path, f)) 
                     and f.lower().startswith('class')]
    
    if not class_folders:
        print(f"❌ No class folders found in: {docs_path}")
        print("\nPlease organize PDFs in class folders:")
        print("  class1/english/book.pdf")
        print("  class1/mathematics/book.pdf")
        print("  class2/english/book.pdf")
        print("  etc...")
        return
    
    print(f"\n📚 Found {len(class_folders)} class folder(s):")
    for folder in sorted(class_folders):
        print(f"   - {folder}")
    
    print("\n🔄 Starting document processing...")
    print("This may take several minutes depending on number of PDFs...\n")
    print("⚠️  Note: OpenAI API will be used for embeddings (costs apply)\n")
    
    processor = DocumentProcessor()
    
    try:
        processor.process_directory(docs_path)
        print("\n✅ Document processing completed successfully!")
        print(f"📊 Vector database updated at: {settings.FAISS_INDEX_PATH}")
    except Exception as e:
        print(f"\n❌ Error during processing: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

