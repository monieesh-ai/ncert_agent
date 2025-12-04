import os
import fitz  # PyMuPDF
import traceback
from typing import List, Dict
from langchain.text_splitter import RecursiveCharacterTextSplitter
from tqdm import tqdm

from core.config import settings
from services.rag_engine import RAGEngine

class DocumentProcessor:
    def __init__(self):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len
        )
        self.rag_engine = RAGEngine()
    
    def extract_text_from_pdf(self, pdf_path: str) -> List[Dict]:
        """Extract text from PDF with page numbers"""
        doc = fitz.open(pdf_path)
        pages = []
        
        for page_num in tqdm(range(len(doc)), desc="      Extracting", unit="page", leave=False):
            page = doc[page_num]
            text = page.get_text()
            
            pages.append({
                'page_number': page_num + 1,
                'text': text
            })
        
        doc.close()
        return pages
    
    def process_ncert_book(
        self,
        pdf_path: str,
        class_level: int,
        subject: str,
        book_name: str,
        chapter_info: List[Dict]  # [{"chapter": 1, "name": "...", "start_page": 1, "end_page": 20}]
    ) -> None:
        """Process NCERT book and add to vector database"""
        
        pages = self.extract_text_from_pdf(pdf_path)
        
        documents = []
        
        for chapter in chapter_info:
            chapter_pages = [
                p for p in pages 
                if chapter['start_page'] <= p['page_number'] <= chapter['end_page']
            ]
            
            for page in chapter_pages:
                # Split text into chunks
                chunks = self.text_splitter.split_text(page['text'])
                
                for chunk in chunks:
                    if len(chunk.strip()) > 100:  # Skip very short chunks
                        documents.append({
                            'text': chunk,
                            'class': class_level,
                            'subject': subject,
                            'book_name': book_name,
                            'chapter': chapter['chapter'],
                            'chapter_name': chapter['name'],
                            'page': page['page_number']
                        })
        
        # Add to RAG engine
        self.rag_engine.add_documents(documents)
        
        print(f"      ✅ Processed {len(documents)} chunks from {book_name}")
    
    def process_directory(self, directory_path: str) -> None:
        """Process all PDFs organized by class/subject folders"""
        
        print(f"📂 Scanning directory: {directory_path}\n")
        
        # Iterate through class folders (class1, class2, etc.)
        for class_folder in os.listdir(directory_path):
            class_path = os.path.join(directory_path, class_folder)
            
            # Skip if not a directory or doesn't start with 'class'
            if not os.path.isdir(class_path) or not class_folder.lower().startswith('class'):
                continue
            
            # Extract class number (e.g., "class10" -> 10)
            try:
                class_level = int(class_folder.lower().replace('class', '').replace('_', ''))
            except ValueError:
                print(f"⚠️  Skipping invalid folder: {class_folder}")
                continue
            
            print(f"📚 Processing Class {class_level}...")
            
            # Iterate through subject folders
            for subject_folder in os.listdir(class_path):
                subject_path = os.path.join(class_path, subject_folder)
                
                # Skip if not a directory
                if not os.path.isdir(subject_path):
                    continue
                
                subject_name = subject_folder.replace('_', ' ').title()
                print(f"   📖 Subject: {subject_name}")
                
                # Process all PDFs in this subject folder
                pdf_count = 0
                for filename in os.listdir(subject_path):
                    if filename.lower().endswith('.pdf'):
                        pdf_path = os.path.join(subject_path, filename)
                        book_name = filename.replace('.pdf', '')
                        
                        print(f"      📄 Processing: {filename}")
                        
                        # Treating entire book as one chapter for now
                        chapter_info = [{
                            "chapter": 1,
                            "name": "Full Book",
                            "start_page": 1,
                            "end_page": 9999
                        }]
                        
                        try:
                            self.process_ncert_book(
                                pdf_path=pdf_path,
                                class_level=class_level,
                                subject=subject_name,
                                book_name=book_name,
                                chapter_info=chapter_info
                            )
                            pdf_count += 1
                        except Exception as e:
                            print(f"         ❌ Error processing {filename}: {type(e).__name__}: {e}")
                            print(traceback.format_exc().strip())
                
                if pdf_count > 0:
                    print(f"   ✅ Processed {pdf_count} PDF(s) for {subject_name}\n")
                else:
                    print(f"   ⚠️  No PDFs found in {subject_name}\n")

