import os
import faiss
import numpy as np
import re
import random
from typing import List, Dict, Optional, Union, Any
import pickle
from tqdm import tqdm
from functools import lru_cache
import hashlib
from threading import Lock
import anyio

from core.config import settings
from core.logging_config import get_logger
from services.embeddings import create_embeddings_provider

logger = get_logger(__name__)

# Import LLM client based on provider
if settings.LLM_PROVIDER == "ollama":
    from services.ollama_client import OllamaClientWrapper
    logger.info(f"🦙 Using Ollama with model: {settings.OLLAMA_MODEL}")
else:
    from openai import OpenAI
    logger.info(f"🤖 Using OpenAI with model: {settings.OPENAI_MODEL}")


class RAGEngine:
    """
    RAG Engine for NCERT content retrieval and generation.
    Implements singleton pattern to avoid re-initialization.
    """
    _instance: Optional['RAGEngine'] = None
    _lock: Lock = Lock()
    _initialized: bool = False
    
    def __new__(cls):
        """Singleton pattern implementation"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(RAGEngine, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize RAG Engine (only once due to singleton)"""
        if RAGEngine._initialized:
            return
        
        with RAGEngine._lock:
            if RAGEngine._initialized:
                return
            
            self._initialize()
            RAGEngine._initialized = True
    
    def _initialize(self):
        """Internal initialization method"""
        # Initialize LLM client based on provider
        if settings.LLM_PROVIDER == "ollama":
            self.client = OllamaClientWrapper()
            self.model = settings.OLLAMA_MODEL
            # Check if Ollama is running
            if not self.client.check_connection():
                logger.warning("⚠️  Ollama server not running! Start Ollama with: ollama serve")
        else:
            self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
            self.model = settings.OPENAI_MODEL
        
        self.embedder = create_embeddings_provider()
        self.dimension = self.embedder.get_dimension()
        self.index_path = os.path.join(settings.FAISS_INDEX_PATH, "index.faiss")
        self.metadata_path = os.path.join(settings.FAISS_INDEX_PATH, "metadata.pkl")
        
        # Embedding cache for faster repeated queries (LRU cache with 100 entries)
        # Use OrderedDict for proper LRU behavior
        from collections import OrderedDict
        self._embedding_cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._cache_max_size = 100
        self._cache_lock = Lock()
        
        # FAISS index lock for thread-safe operations
        self._index_lock = Lock()
        
        # GPU resources (create once, reuse)
        self._gpu_res = None
        if settings.USE_GPU:
            try:
                self._gpu_res = faiss.StandardGpuResources()
            except:
                self._gpu_res = None
        
        # Load or create FAISS index
        with self._index_lock:
            if os.path.exists(self.index_path):
                self.cpu_index = faiss.read_index(self.index_path)
                # Verify dimension matches
                if self.cpu_index.d != self.dimension:
                    raise ValueError(f"FAISS index dimension mismatch: expected {self.dimension}, got {self.cpu_index.d}")
                
                # Transfer to GPU if available
                if settings.USE_GPU and self._gpu_res:
                    try:
                        self.gpu_index = faiss.index_cpu_to_gpu(self._gpu_res, 0, self.cpu_index)
                        self.index = self.gpu_index
                    except:
                        self.index = self.cpu_index
                else:
                    self.index = self.cpu_index
                
                with open(self.metadata_path, 'rb') as f:
                    self.metadata = pickle.load(f)
            else:
                self.cpu_index = self._create_index()
                self.index = self.cpu_index
                self.metadata = []
    
    def _create_index(self):
        """Create a new FAISS index (CPU-based for serialization)"""
        # Always create CPU index for saving
        return faiss.IndexFlatL2(self.dimension)
    
    def _get_embedding(self, text: str) -> np.ndarray:
        """Generate embedding via configured provider with caching"""
        # Create cache key from text hash
        text_hash = hashlib.md5(text.encode()).hexdigest()
        
        # Check cache first (thread-safe)
        with self._cache_lock:
            if text_hash in self._embedding_cache:
                # Move to end (most recently used)
                embedding = self._embedding_cache.pop(text_hash)
                self._embedding_cache[text_hash] = embedding
                return embedding.copy()
        
        # Generate embedding
        embedding = self.embedder.get_embedding(text)
        
        # Cache it (with size limit, thread-safe)
        with self._cache_lock:
            if len(self._embedding_cache) >= self._cache_max_size:
                # Remove oldest entry (LRU eviction)
                self._embedding_cache.popitem(last=False)
            
            self._embedding_cache[text_hash] = embedding.copy()
        
        return embedding
    
    def add_documents(self, documents: List[Dict]):
        """Add documents to FAISS index with progress bar"""
        logger.info(f"🔄 Generating embeddings for {len(documents)} chunks...")
        
        embeddings = []
        metadata_to_add = []
        
        for doc in tqdm(documents, desc="   Embedding", unit="chunk"):
            text = doc['text']
            embedding = self._get_embedding(text)
            embeddings.append(embedding)
            
            # Store metadata
            metadata_to_add.append({
                'text': text,
                'class': doc.get('class'),
                'subject': doc.get('subject'),
                'chapter': doc.get('chapter'),
                'chapter_name': doc.get('chapter_name', ''),  # Store chapter name for meaningful topic suggestions
                'page': doc.get('page'),
                'book_name': doc.get('book_name')
            })
        
        # Convert to numpy array
        embeddings_array = np.array(embeddings, dtype='float32')
        
        # Thread-safe FAISS operations
        with self._index_lock:
            # Add to CPU index (for saving)
            if hasattr(self, 'cpu_index'):
                self.cpu_index.add(embeddings_array)
            else:
                self.cpu_index = self._create_index()
                self.cpu_index.add(embeddings_array)
            
            # Update metadata
            self.metadata.extend(metadata_to_add)
            
            # Update GPU index if using GPU (reuse GPU resources)
            if settings.USE_GPU and self._gpu_res:
                try:
                    self.gpu_index = faiss.index_cpu_to_gpu(self._gpu_res, 0, self.cpu_index)
                    self.index = self.gpu_index
                except:
                    self.index = self.cpu_index
            else:
                self.index = self.cpu_index
        
        # Save CPU index (GPU indexes can't be serialized)
        logger.info(f"💾 Saving to database...")
        faiss.write_index(self.cpu_index, self.index_path)
        with open(self.metadata_path, 'wb') as f:
            pickle.dump(self.metadata, f)
    
    def search(self, query: str, k: int = 5, class_level: Optional[int] = None, subject: Optional[str] = None, topic: Optional[str] = None) -> List[Dict]:
        """Search for relevant documents, optionally filtered by class level, subject, and topic"""
        
        # Enhance query with class and subject information for better semantic matching
        enhanced_query = query
        if class_level is not None:
            enhanced_query = f"Class {class_level} {enhanced_query}"
        if subject is not None:
            enhanced_query = f"{subject} {enhanced_query}"
        
        query_embedding = self._get_embedding(enhanced_query)
        
        # Search in FAISS - get MANY more results when filtering is needed
        # This ensures we have enough results after filtering
        is_general_query = any(word in query.lower() for word in ['name', 'list', 'how many', 'what are', 'examples', 'some'])
        
        # Optimized multiplier when filtering by class/subject
        # Reduced from 50x to 20x for faster search (still ensures good matches)
        if class_level is not None or subject is not None:
            multiplier = 20  # Search 20x more results (optimized from 50x for speed)
        elif is_general_query:
            multiplier = 5  # Reduced from 8x
        else:
            multiplier = 1
        
        search_k = k * multiplier
        
        # Thread-safe FAISS search
        with self._index_lock:
            distances, indices = self.index.search(np.array([query_embedding]), search_k)
            # Copy metadata while holding lock
            metadata_copy = self.metadata.copy()
        
        # Collect all filtered results first (no early break)
        results = []
        for i, idx in enumerate(indices[0]):
            if idx >= len(metadata_copy):
                continue
                
            result = metadata_copy[idx].copy()
            
            # Filter by class level if specified
            if class_level is not None:
                doc_class = result.get('class')
                # Convert to int if it's a string
                if isinstance(doc_class, str):
                    try:
                        doc_class = int(doc_class)
                    except (ValueError, TypeError):
                        continue
                # Skip if class doesn't match
                if doc_class != class_level:
                    continue
            
            # Filter by subject if specified
            # Use flexible matching for subject names (handle variations like "Geography-1-Fundamentals Of Human Geography" vs "Geography")
            if subject is not None:
                doc_subject = result.get('subject', '').lower()
                subject_lower = subject.lower()
                
                # EXCLUDE "Fullpdf" - it contains mixed subjects and reduces quality
                if 'fullpdf' in doc_subject:
                    continue
                
                # Extract base subject name (before hyphen or special characters)
                doc_base = doc_subject.split('-')[0].split('_')[0].strip()
                subject_base = subject_lower.split('-')[0].split('_')[0].strip()
                
                # Match if exact match or base match
                if doc_subject != subject_lower and doc_base != subject_base:
                    # Also check if subject is contained in doc_subject or vice versa
                    if subject_lower not in doc_subject and doc_subject not in subject_lower:
                        continue
            
            # Filter by topic if specified (topic could be in chapter_name or search query)
            # For topic filtering, we use a lenient approach - prioritize topic matches but don't strictly exclude
            # This allows general concepts within the subject even if not in that specific topic chapter
            topic_match = True  # Default to True if no topic filter
            
            if topic is not None:
                topic_lower = topic.lower()
                doc_chapter = result.get('chapter_name', '').lower()
                doc_text = result.get('text', '').lower()
                
                # Topic should match chapter name or be present in text
                # Also check if topic keywords are in the text
                topic_words = [w for w in topic_lower.split() if len(w) > 3]  # Only significant words
                topic_match = (
                    topic_lower in doc_chapter or 
                    topic_lower in doc_text or
                    any(word in doc_text for word in topic_words) or
                    any(word in doc_chapter for word in topic_words)
                )
                # Don't skip - include all subject-matched results, just mark topic match for sorting
            
            result['score'] = float(distances[0][i])
            result['topic_match'] = topic_match  # Mark if topic matches for prioritization
            
            results.append(result)
        
        # Sort results: prioritize topic matches, then by score
        if topic is not None:
            results.sort(key=lambda x: (not x.get('topic_match', False), x.get('score', float('inf'))))
        else:
            # Sort by score only if no topic filter
            results.sort(key=lambda x: x.get('score', float('inf')))
        
        # STRICT FILTERING: If no results found, return empty list (no fallback to other classes/subjects)
        if len(results) == 0 and (class_level is not None or subject is not None):
            logger.warning(f"⚠️  No documents found for Class {class_level}, Subject {subject}. Please ensure documents are processed for this class and subject.")
            return []
        
        return results[:k]  # Return top k results after sorting
    
    def _is_conversational_message(self, query: str, conversation_context: str = "") -> bool:
        """Check if the query is a conversational message (greeting, thanks, acknowledgment, etc.)"""
        query_lower = query.lower().strip()
        words = query_lower.split()
        
        # Check for greetings (short messages)
        greeting_patterns = ['hi', 'hello', 'hey', 'bye', 'goodbye']
        if len(words) <= 3:
            for pattern in greeting_patterns:
                if pattern in query_lower:
                    return True
        
        # Check for acknowledgments/appreciations (can be longer)
        # If there's conversation context, it's likely an acknowledgment
        acknowledgment_indicators = [
            'thank', 'thanks', 'appreciate', 'grateful', 'helpful',
            'good', 'great', 'nice', 'perfect', 'excellent', 'awesome',
            'ok', 'okay', 'alright', 'sure', 'got it', 'understood',
            'clear', 'clarified', 'makes sense', 'i see', 'i understand',
            'acknowledge', 'acknowledgment', 'appreciation'
        ]
        
        # If there's conversation context and the query contains acknowledgment words, it's likely an acknowledgment
        if conversation_context:
            for indicator in acknowledgment_indicators:
                if indicator in query_lower:
                    # Additional check: if the query is mostly acknowledgment words, it's conversational
                    acknowledgment_words = sum(1 for word in words if any(ind in word for ind in acknowledgment_indicators))
                    if acknowledgment_words >= 1 and len(words) <= 10:  # Allow up to 10 words for acknowledgments
                        return True
        
        return False

    def _is_translation_request(self, query: str) -> Optional[Dict[str, str]]:
        """Detect if the user is asking for a translation - simplified version"""
        # Let the AI handle translation naturally
        # Only catch very obvious translation requests for special handling
        query_lower = query.lower()
        
        # Simple check for translation keywords
        translation_keywords = ['translate', 'translation', 'how do you say', 'what is', 'in hindi', 'in english']
        
        # If query contains translation indicators and language names
        has_translation_keyword = any(keyword in query_lower for keyword in translation_keywords[:4])
        has_language = 'hindi' in query_lower or 'english' in query_lower
        
        # For now, return None to let AI handle naturally
        # Can be enhanced later if needed
        return None

    async def _handle_translation_request(self, phrase: str, target_language: str) -> Dict:
        """Use the LLM to provide a high-quality translation with pronunciation."""
        target_language_title = target_language.capitalize()
        prompt = f"""
Translate the phrase "{phrase}" into {target_language_title}.

**Note:** If the phrase contains spelling mistakes or typos, interpret the intended meaning and translate the correct version.

Provide:
1. The translated phrase.
2. The pronunciation/transliteration in Latin script (if applicable).
3. A very brief usage note.
"""

        response = await anyio.to_thread.run_sync(
            lambda: self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a precise translator. Provide accurate translations with pronunciation and a short usage note."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.2,
                max_tokens=256  # Adaptive: short translation responses
            )
        )

        translated_text = response.choices[0].message.content.strip()

        answer = f"**Translation of \"{phrase}\" into {target_language_title}:**\n\n{translated_text}"

        return {
            "answer": answer,
            "metadata": {
                "type": "translation",
                "target_language": target_language_title,
                "sources": []
            }
        }

    async def _generate_general_concept_answer(
        self,
        query: str,
        class_level: Optional[int],
        subject: Optional[str],
        conversation_context: str = ""
    ) -> Dict:
        """Fallback to LLM for general concept questions when RAG has no direct match."""

        # Extract subject from query if not provided
        query_lower = query.lower()
        if not subject:
            # Try to detect subject from query
            if any(word in query_lower for word in ['math', 'mathematics', 'maths']):
                subject = 'mathematics'
            elif any(word in query_lower for word in ['physics']):
                subject = 'physics'
            elif any(word in query_lower for word in ['chemistry']):
                subject = 'chemistry'
            elif any(word in query_lower for word in ['biology', 'botany', 'zoology']):
                subject = 'biology'
            elif any(word in query_lower for word in ['english']):
                subject = 'english'
            elif any(word in query_lower for word in ['hindi']):
                subject = 'hindi'
        
        # Extract class level from query if not provided
        if not class_level:
            import re
            class_match = re.search(r'\bclass\s*(\d+)\b', query_lower)
            if class_match:
                class_level = int(class_match.group(1))

        context_lines = []
        if subject:
            context_lines.append(f"Subject: {subject}")
        if class_level:
            context_lines.append(f"Class Level: {class_level}")

        system_context = "\n".join(context_lines) if context_lines else "NCERT syllabus context"

        # Include conversation history if available
        conversation_prefix = ""
        if conversation_context:
            conversation_prefix = f"""Previous Conversation:
{conversation_context}

---
"""

        # Extract subject from query if not provided
        query_lower = query.lower()
        if not subject:
            # Try to detect subject from query
            if any(word in query_lower for word in ['math', 'mathematics', 'maths']):
                subject = 'mathematics'
            elif any(word in query_lower for word in ['physics']):
                subject = 'physics'
            elif any(word in query_lower for word in ['chemistry']):
                subject = 'chemistry'
            elif any(word in query_lower for word in ['biology', 'botany', 'zoology']):
                subject = 'biology'
            elif any(word in query_lower for word in ['english']):
                subject = 'english'
            elif any(word in query_lower for word in ['hindi']):
                subject = 'hindi'
        
        # Extract class level from query if not provided
        if not class_level:
            import re
            class_match = re.search(r'\bclass\s*(\d+)\b', query_lower)
            if class_match:
                class_level = int(class_match.group(1))
        
        # Build strict subject restriction message
        subject_restriction = ""
        if subject:
            subject_restriction = f"""
- **STRICT SUBJECT RESTRICTION:** This question is about {subject}. 
- **DO NOT include content from other subjects:**
  - If {subject} is Mathematics: DO NOT include Physics topics (mechanics, electricity, equilibrium, etc.) or Chemistry topics (reactions, compounds, etc.)
  - If {subject} is Physics: DO NOT include Chemistry topics (reactions, compounds, etc.) or Biology topics (cells, organs, etc.)
  - If {subject} is Chemistry: DO NOT include Physics topics (mechanics, electricity, etc.) or Biology topics (cells, organs, respiration, etc.)
  - If {subject} is Biology: DO NOT include Chemistry topics (reactions, compounds, etc.) or Physics topics (mechanics, etc.)
- **ONLY use content relevant to {subject}** from NCERT Class {class_level if class_level else 'appropriate class'} {subject} textbook
"""

        prompt = f"""{conversation_prefix}
You are an NCERT-aligned tutor. Provide a clear, concise answer to the student's question.

Question: {query}
Context: {system_context}
{subject_restriction}

Guidelines:
- **🚨 CRITICAL - FOLLOW-UP QUESTIONS:** If there is a "Previous Conversation" above, READ IT FIRST! The current question likely refers to topics discussed earlier.
- **Follow-up detection:** Questions like "give me code", "show example", "sample program", "explain more", "in C/Python/Java" are ALWAYS about the previous topic.
- **Example:** If they asked about "Fibonacci" before and now say "send me C program", generate a Fibonacci program in C, NOT something else.
- For follow-up questions, answer based on the previous conversation topic, NOT general NCERT content.
- **IMPORTANT - TYPOS:** If the question contains spelling mistakes or typos, understand the intended meaning and answer accordingly. For example, "photosinthesis" → "photosynthesis", "pythagorian" → "pythagorean", "afbau" → "aufbau principle". Do NOT mention the typo unless it's unclear what they meant.
- If the query is completely unclear due to typos, politely ask for clarification with a suggestion of what you think they meant.
- Base the answer on NCERT concepts and terminology (unless it's a follow-up about previous conversation).
- Give a short explanation (3-4 sentences) focusing on key points students must know.
- If multiple interpretations exist, mention the most relevant ones for the NCERT curriculum.
- DO NOT include any citations, references, or sources in your answer.
- DO NOT mention specific NCERT chapters or page numbers.
- **Code formatting:** If providing code, ALWAYS use proper markdown code blocks with language tags (```python, ```c, ```java, etc.).
- **Mathematical equations:** ALWAYS format mathematical equations using LaTeX syntax:
  - For inline equations: Use single dollar signs like $x = sqrt(a^2 + b^2)$ or $E = mc^2$
  - For block/display equations: Use double dollar signs like $$a = sqrt(3^2 + 4^2) = sqrt(9 + 16) = sqrt(25) = 5$$
  - Examples: Use $x^2 + y^2 = r^2$ for inline, and $$frac(-b ± sqrt(b^2 - 4ac), 2a)$$ for display equations
  - Always wrap ALL mathematical expressions, formulas, equations, fractions, roots, and symbols in proper LaTeX delimiters ($ or $$)
  - Note: Use LaTeX commands like sqrt, frac, pm, etc. with backslashes in the actual output
"""

        system_message = f"You are a precise NCERT subject expert for {subject if subject else 'NCERT subjects'}. Provide accurate, student-friendly explanations without citing specific sources or references."
        if subject:
            system_message += f" CRITICAL: Only provide content about {subject}. DO NOT include topics from other subjects (Physics, Chemistry, Biology, etc.)."

        # Adaptive max_tokens based on query complexity - increased for comprehensive responses
        query_word_count = len(query.split())
        if query_word_count <= 3:
            max_tokens = 512  # Very short queries - increased from 256
        elif query_word_count <= 6:
            max_tokens = 1024  # General queries - increased from 512
        else:
            max_tokens = 2048  # Complex queries - increased from 1024

        response = await anyio.to_thread.run_sync(
            lambda: self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": system_message
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
                max_tokens=max_tokens
            )
        )

        answer_text = response.choices[0].message.content.strip()
        
        # Add disclaimer at the end
        disclaimer = "\n\n---\n\n⚠️ **Note:** This answer is based on general educational knowledge and may not be directly from NCERT textbooks. For exact NCERT content, please refer to your textbook or ask a more specific question."

        return {
            "answer": answer_text + disclaimer,
            "metadata": {
                "type": "general_concept",
                "sources": [],
                "is_general_knowledge": True
            }
        }
    
    def _get_conversation_history(self, session_id: int, num_messages: int = 4, truncate: bool = True) -> str:
        """
        Get recent conversation history for context.
        Returns a formatted string with the last few exchanges.
        Optimized to 4 messages (2 exchanges) for faster processing while maintaining context.
        
        Args:
            session_id: Chat session ID
            num_messages: Number of messages to retrieve
            truncate: If True, truncate long messages (except question papers). If False, return full content.
        """
        if not session_id:
            return ""
        
        db = None
        try:
            from db.session import SessionLocal
            from db.models import ChatMessage
            
            db = SessionLocal()
            
            # Get last N messages (excluding the current one being processed)
            messages = db.query(ChatMessage).filter(
                ChatMessage.session_id == session_id
            ).order_by(ChatMessage.created_at.desc()).limit(num_messages).all()
            
            if not messages:
                return ""
            
            # Reverse to get chronological order
            messages = list(reversed(messages))
            
            # Format as conversation
            context_lines = []
            for msg in messages:
                role = "User" if msg.role == "user" else "Assistant"
                # For answer key requests, don't truncate (full question paper needed)
                # Otherwise, truncate very long messages to keep context manageable
                # Optimized limit for faster processing (300 chars instead of 400)
                # Check if this is likely a question paper (long message with sections)
                is_question_paper = ('section a:' in msg.content.lower() or 
                                    'examination paper' in msg.content.lower() or
                                    'multiple choice questions' in msg.content.lower())
                
                if not truncate or is_question_paper:
                    # Don't truncate if truncate=False or if it's a question paper
                    content = msg.content
                else:
                    content = msg.content[:300] if len(msg.content) > 300 else msg.content
                context_lines.append(f"{role}: {content}")
            
            return "\n".join(context_lines)
            
        except Exception as e:
            # If there's any error fetching history, continue without it
            logger.warning(f"Could not fetch conversation history: {e}")
            return ""
        finally:
            # Ensure DB session is always closed
            if db:
                db.close()
    
    async def _handle_answer_key_request(
        self,
        query: str,
        conversation_context: str,
        class_level: Optional[int],
        subject: Optional[str]
    ) -> Dict:
        """
        Handle answer key requests for previously generated question papers.
        Extracts the question paper from conversation context and generates answers.
        """
        
        # Extract the question paper from conversation context
        # The conversation_context should already contain the full question paper from the most recent assistant message
        question_paper_text = ""
        
        # Remove "Assistant:" prefix if present
        if conversation_context.startswith("Assistant:"):
            question_paper_text = conversation_context.replace("Assistant:", "").strip()
        else:
            # Try to extract from "Assistant:" messages
            parts = conversation_context.split('Assistant:')
            if len(parts) > 1:
                # Get the last assistant message (most recent)
                question_paper_text = parts[-1].strip()
            else:
                # Use full context
                question_paper_text = conversation_context.strip()
        
        # Verify it's actually a question paper
        if not ('section a:' in question_paper_text.lower() or 
                'examination paper' in question_paper_text.lower() or
                'multiple choice questions' in question_paper_text.lower()):
            logger.warning("Extracted text doesn't appear to be a question paper")
            # Try to find question paper in the text
            lines = question_paper_text.split('\n')
            in_question_paper = False
            question_paper_lines = []
            
            for line in lines:
                # Detect start of question paper
                if ('examination paper' in line.lower() or 
                    ('section a:' in line.lower() and 'multiple choice' in line.lower()) or
                    'question paper' in line.lower()):
                    in_question_paper = True
                
                if in_question_paper:
                    question_paper_lines.append(line)
                    # Detect end of question paper
                    if 'end of question paper' in line.lower():
                        break
            
            if question_paper_lines:
                question_paper_text = '\n'.join(question_paper_lines)
        
        # Final verification
        if not question_paper_text or len(question_paper_text) < 100:
            logger.error("Could not extract valid question paper")
            question_paper_text = conversation_context
        
        context_lines = []
        if subject:
            context_lines.append(f"Subject: {subject}")
        if class_level:
            context_lines.append(f"Class Level: {class_level}")
        
        system_context = "\n".join(context_lines) if context_lines else "NCERT syllabus context"
        
        prompt = f"""**QUESTION PAPER TO ANSWER:**

{question_paper_text}

---

**Your Task:**
You MUST generate a COMPLETE ANSWER KEY for the EXACT question paper shown above.

**🚨 CRITICAL INSTRUCTIONS:**
1. **READ the question paper CAREFULLY** - Extract EVERY SINGLE question from Section A, Section B, and Section C
2. **Answer ONLY the questions shown above** - Do NOT create new questions or answer different questions
3. **For Section A (MCQ):** 
   - Provide the correct option (A, B, C, or D) for EACH question
   - Include a brief explanation for why that option is correct
4. **For Section B (Short Answer):**
   - Provide KEY POINTS and KEYWORDS that must be present in student answers
   - List important concepts, terms, and facts that should be mentioned
   - Do NOT provide full answers - only the essential points for evaluation
   - Format as bullet points for easy checking
5. **For Section C (Long Answer):**
   - Provide KEY POINTS, KEYWORDS, and MAIN CONCEPTS that must be present
   - List important points that should be covered in the answer
   - Include expected structure/flow of the answer
   - Do NOT provide full answers - only the essential points for evaluation
   - Format as bullet points organized by sub-topics
6. **Match the question numbers exactly** - Question 1 in Section A should be answered as Question 1 in the answer key
7. **Answer ALL questions** - Do not skip any questions

**IMPORTANT FOR TEACHERS:**
- This answer key is designed for quick evaluation of student answer sheets
- Teachers should check if the key points/keywords are present in student answers
- Marks can be allocated based on how many key points are covered
- Full answers are NOT required - focus on essential points only

**Answer Key Format:**

---

**ANSWER KEY FOR TEACHERS**

**SECTION A: Multiple Choice Questions**

1. **Answer:** [Correct option: A/B/C/D]
   **Explanation:** [Brief explanation of why this is correct]

2. **Answer:** [Correct option: A/B/C/D]
   **Explanation:** [Brief explanation of why this is correct]

[Continue for ALL MCQ questions in the exact order they appear in the question paper]

---

**SECTION B: Short Answer Questions - Key Points**

1. **Key Points to Check:**
   - [Key point 1 that must be present]
   - [Key point 2 that must be present]
   - [Key point 3 that must be present]
   - [Important keyword/concept 1]
   - [Important keyword/concept 2]

2. **Key Points to Check:**
   - [Key point 1 that must be present]
   - [Key point 2 that must be present]
   - [Continue for all key points]

[Continue for ALL short answer questions in the exact order they appear]

---

**SECTION C: Long Answer Questions - Key Points**

1. **Key Points to Check:**
   **Introduction:**
   - [Key point 1]
   - [Key point 2]
   
   **Main Content:**
   - [Key point 1]
   - [Key point 2]
   - [Key point 3]
   - [Important concept/keyword 1]
   - [Important concept/keyword 2]
   
   **Conclusion:**
   - [Key point 1]
   - [Key point 2]

2. **Key Points to Check:**
   [Continue with same format for all long answer questions]

[Continue for ALL long answer questions in the exact order they appear]

---

**🚨 REMINDER:**
- Answer ONLY the questions from the question paper shown above
- Do NOT generate answers for different questions
- Match each question number exactly
- Base all key points on NCERT syllabus content for {system_context}
- Focus on ESSENTIAL POINTS and KEYWORDS only - not full answers
- Format should be easy for teachers to quickly check student answer sheets"""
        
        try:
            response = await anyio.to_thread.run_sync(
                lambda: self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are an expert NCERT tutor. Generate accurate, detailed answer keys for question papers based on NCERT syllabus."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,  # Lower temperature for accuracy
                    max_tokens=2000  # Answer key generation
                )
            )
            
            answer = response.choices[0].message.content.strip()
            
            return {
                "answer": answer,
                "metadata": {
                    "type": "answer_key",
                    "sources": []
                }
            }
        except Exception as e:
            logger.error(f"Error generating answer key: {e}", exc_info=True)
            return {
                "answer": f"I apologize, but I encountered an error while generating the answer key. Please try again or re-request the question paper first.",
                "metadata": {
                    "type": "error",
                    "sources": []
                }
            }
    
    async def _handle_follow_up_question(
        self,
        query: str,
        conversation_context: str,
        class_level: Optional[int],
        subject: Optional[str]
    ) -> Dict:
        """
        Handle follow-up questions that reference previous conversation.
        Uses ONLY conversation context, skips RAG search entirely.
        """
        
        context_lines = []
        if subject:
            context_lines.append(f"Subject: {subject}")
        if class_level:
            context_lines.append(f"Class Level: {class_level}")
        
        system_context = "\n".join(context_lines) if context_lines else "NCERT syllabus context"
        
        prompt = f"""Previous Conversation:
{conversation_context}

---

Current Question: {query}
Context: {system_context}

**🚨 CRITICAL INSTRUCTIONS:**
This is a FOLLOW-UP question referring to the previous conversation above.

**Your Task:**
1. **READ the previous conversation carefully** to understand what topic was discussed
2. **Answer the current question based on that previous topic**
3. **DO NOT introduce new topics** - stay focused on what was discussed before

**Examples:**
- Previous: "Fibonacci series example"
  Current: "Using C program?" 
  → Generate Fibonacci series code IN C

- Previous: "Explain photosynthesis"
  Current: "Give me more examples"
  → Provide more examples of PHOTOSYNTHESIS

- Previous: "What is recursion?"
  Current: "Show me Python code"
  → Show Python code for RECURSION

**Code Formatting:**
- Use proper markdown code blocks with language tags (```python, ```c, ```java, etc.)

**Mathematical Equations Formatting:**
- ALWAYS format mathematical equations using LaTeX syntax:
  - For inline equations: Use single dollar signs like $x = sqrt(a^2 + b^2)$ or $E = mc^2$
  - For block/display equations: Use double dollar signs like $$a = sqrt(3^2 + 4^2) = 5$$
  - Examples: $x^2 + y^2 = r^2$ for inline, $$frac(-b ± sqrt(b^2 - 4ac), 2a)$$ for display
  - Always wrap ALL mathematical expressions, formulas, equations, fractions, roots, and symbols in proper LaTeX delimiters ($ or $$)
  - Note: Use LaTeX commands like sqrt, frac, pm, etc. with backslashes in the actual output
- ALWAYS use proper markdown code blocks with language tags
- Example: ```python ... ``` or ```c ... ```

**Important:**
- Stay focused on the PREVIOUS TOPIC from the conversation
- Be concise but complete
- Use clear explanations and examples
- DO NOT cite NCERT sources (this is based on conversation context)
"""
        
        # Adaptive max_tokens for follow-up questions - increased for comprehensive responses
        query_word_count = len(query.split())
        if query_word_count <= 3:
            max_tokens = 512  # Increased from 256
        elif query_word_count <= 6:
            max_tokens = 1024  # Increased from 512
        else:
            max_tokens = 2048  # Increased from 1024

        response = await anyio.to_thread.run_sync(
            lambda: self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                        "content": "You are a helpful AI tutor. Follow-up questions ALWAYS refer to the previous conversation topic. Answer based on conversation context, not external knowledge. Provide comprehensive, detailed responses that fully address the question."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
                max_tokens=max_tokens
            )
        )
        
        answer_text = response.choices[0].message.content.strip()
        
        return {
            "answer": answer_text,
            "metadata": {
                "type": "follow_up",
                "sources": [],
                "is_follow_up": True
            }
        }
    
    def _is_answer_key_request(self, query: str, conversation_context: str) -> bool:
        """
        Detect if the user is asking for an answer key/solutions to a previously generated question paper.
        """
        query_lower = query.lower().strip()
        
        # Keywords that indicate answer key request
        answer_key_keywords = [
            'answer key', 'answerkey', 'answers', 'solutions', 'solution',
            'provide answers', 'give answers', 'show answers', 'send answers',
            'answer sheet', 'answer paper', 'key answers', 'correct answers',
            'generate answer key', 'create answer key', 'get answer key'
        ]
        
        # Check if query contains answer key keywords
        has_answer_key_keyword = any(keyword in query_lower for keyword in answer_key_keywords)
        
        # Check if conversation context contains a question paper
        has_question_paper = False
        if conversation_context:
            context_lower = conversation_context.lower()
            # Look for question paper indicators
            question_paper_indicators = [
                'section a:', 'section b:', 'section c:',
                'multiple choice questions', 'short answer questions', 'long answer questions',
                'examination paper', 'question paper', 'marks'
            ]
            has_question_paper = any(indicator in context_lower for indicator in question_paper_indicators)
        
        return has_answer_key_keyword and has_question_paper
    
    def _is_follow_up_question(self, query: str, conversation_context: str) -> bool:
        """
        Detect if this is a follow-up question referring to previous conversation.
        Returns True if the question is clearly asking for variations/extensions of previous topic.
        """
        if not conversation_context:
            return False
        
        query_lower = query.lower().strip()
        
        # Strong indicators of follow-up questions
        follow_up_patterns = [
            # Code variations
            'in python', 'in c', 'in java', 'in javascript', 'in c++',
            'using python', 'using c', 'using java', 'using javascript',
            'python code', 'c code', 'java code', 'c program', 'javascript code',
            
            # Request variations
            'show me', 'give me', 'send me', 'write', 'generate',
            'code for', 'program for', 'example', 'sample',
            
            # Modifications
            'make it', 'convert', 'translate', 'rewrite',
            'with', 'without', 'add', 'remove',
            
            # Clarifications
            'explain more', 'what about', 'how about', 'tell me more',
            'also', 'too', 'as well'
        ]
        
        # Check if query contains follow-up patterns
        for pattern in follow_up_patterns:
            if pattern in query_lower:
                return True
        
        # Check if query is very short (< 7 words) and mentions programming languages
        words = query_lower.split()
        if len(words) <= 7:
            programming_terms = ['python', 'java', 'javascript', 'code', 'program', 'function', 'recursive', 'iterative']
            if any(term in query_lower for term in programming_terms):
                return True
        
        return False
    
    def _extract_keywords(self, query: str) -> str:
        """Extract main keywords/topic from a query - simplified version"""
        # Let the AI understand the query naturally without hardcoded patterns
        # Just do minimal cleanup
        cleaned = query.strip().rstrip('?.,!')
        
        # Return the query as-is - AI is smart enough to understand
        return cleaned if cleaned else query
    
    def _extract_topics_from_pdfs(self, class_level: int, subject: str) -> List[str]:
        """Extract chapter/lesson names from PDFs by analyzing structure and formatting"""
        import fitz  # PyMuPDF
        from core.config import settings
        
        topics = set()
        ncert_books_path = settings.NCERT_DOCS_PATH
        class_folder = f"class{class_level}"
        class_path = os.path.join(ncert_books_path, class_folder)
        
        if not os.path.exists(class_path):
            logger.warning(f"Class folder not found: {class_path}")
            return []
        
        # Normalize subject name to match folder structure
        subject_lower = subject.lower()
        subject_folder = None
        
        # Find matching subject folder
        for folder in os.listdir(class_path):
            folder_path = os.path.join(class_path, folder)
            if not os.path.isdir(folder_path):
                continue
            
            folder_lower = folder.lower()
            # Check if subject matches folder name
            if (subject_lower in folder_lower or 
                any(keyword in folder_lower for keyword in subject_lower.split()) or
                any(keyword in subject_lower for keyword in folder_lower.split('-' if '-' in folder_lower else ' '))):
                subject_folder = folder
                break
        
        if not subject_folder:
            logger.warning(f"Subject folder not found for {subject} in {class_path}")
            return []
        
        subject_path = os.path.join(class_path, subject_folder)
        
        # Get main PDF files (exclude answer keys, appendices, etc.)
        pdf_files = []
        exclude_patterns = ['an.pdf', 'a1.pdf', 'a2.pdf', 'lp.pdf', 'ps.pdf', 'cc.jpg']
        for filename in os.listdir(subject_path):
            if filename.lower().endswith('.pdf'):
                if not any(filename.lower().endswith(pat) for pat in exclude_patterns):
                    pdf_files.append(os.path.join(subject_path, filename))
        
        # Sort PDFs by filename to process in order
        pdf_files.sort()
        
        # Patterns to identify questions (to exclude them)
        question_patterns = [
            r'\?',  # Contains question mark
            r'^(How|What|Why|Which|Where|When|Who|Whose|Whom)\s+',  # Starts with question words
            r'^(Arrange|Differentiate|Summarise|Summarize|Compare|Explain|Describe|Define|List|Name|State|Write|Calculate|Find|Solve|Prove|Show|Identify|Classify|Distinguish|Give|Draw|Label|Match|Fill|Complete|Choose|Select)',  # Action verbs that start questions
            r'^(For the following|If |Table \d+|Fig\.\d+|Figure \d+|Example \d+|Ex\.\d+|Q\.\d+|Question \d+)',  # Figure/table/example captions
            r'^(The average|A low cost|Pragya tested)',  # Question stems
        ]
        
        # Extract chapter/lesson names from PDFs
        for pdf_path in pdf_files[:8]:  # Process first 8 PDFs to get more chapters
            try:
                doc = fitz.open(pdf_path)
                
                # Process first 50 pages (usually contain TOC and chapter headings)
                for page_num in range(min(50, len(doc))):
                    page = doc[page_num]
                    
                    # Method 1: Extract full text and look for chapter/lesson patterns
                    full_text = page.get_text()
                    
                    # Pattern 1: "Chapter 1: Matter in Our Surroundings" or "Chapter 1 Matter in Our Surroundings"
                    chapter_patterns = [
                        r'(?:Chapter|CHAP|Ch\.?|Unit|UNIT|Lesson|LESSON)\s*\d+[:\s]+([A-Z][A-Za-z\s]{10,60}?)(?:\n|$|:)',
                        r'^\s*\d+[\.\)]\s+([A-Z][A-Za-z\s]{10,60}?)(?:\n|$|:)',
                    ]
                    
                    for pattern in chapter_patterns:
                        matches = re.finditer(pattern, full_text, re.MULTILINE | re.IGNORECASE)
                        for match in matches:
                            topic_text = match.group(1).strip()
                            # Clean up the topic
                            topic_text = re.sub(r'[:\-–—\.]+$', '', topic_text).strip()
                            
                            # Skip if it looks like a question
                            is_question = any(re.search(pattern, topic_text, re.IGNORECASE) for pattern in question_patterns)
                            if not is_question and 10 <= len(topic_text) <= 80:
                                topic_text = re.sub(r'^\d+[\.\)]\s*', '', topic_text).strip()
                                if len(topic_text) >= 10:
                                        topics.add(topic_text)
                    
                    # Method 2: Extract text blocks with formatting (identify chapter headings)
                    blocks = page.get_text("dict")
                    
                    for block in blocks.get("blocks", []):
                        if "lines" not in block:
                            continue
                        
                        for line in block["lines"]:
                            line_text = ""
                            line_font_size = 0
                            line_is_bold = False
                            line_has_large_font = False
                            
                            for span in line.get("spans", []):
                                span_text = span.get("text", "").strip()
                                font_size = span.get("size", 0)
                                flags = span.get("flags", 0)
                                is_bold = flags & 16  # Bit 4 indicates bold
                                
                                if span_text:
                                    line_text += span_text + " "
                                    line_font_size = max(line_font_size, font_size)
                                    if is_bold:
                                        line_is_bold = True
                                    if font_size > 13:  # Large font indicates heading
                                        line_has_large_font = True
                            
                            line_text = line_text.strip()
                            
                            # Identify chapter/lesson headings: large font (>13) or bold, reasonable length, not questions
                            if line_text and 10 <= len(line_text) <= 80:
                                # Must be large font or bold (indicates heading)
                                if line_font_size > 13 or (line_is_bold and line_font_size > 11):
                                    # Skip if it looks like a question
                                    is_question = any(re.search(pattern, line_text, re.IGNORECASE) for pattern in question_patterns)
                                    
                                    # Skip if it's a figure caption, table, or example
                                    is_caption = bool(re.match(r'^(Table|Fig\.|Figure|Example|Ex\.|Q\.|Question)', line_text, re.IGNORECASE))
                                    
                                    if not is_question and not is_caption:
                                        # Clean the text
                                        clean_text = line_text.strip()
                                        
                                        # Remove common prefixes
                                        clean_text = re.sub(r'^(Chapter|CHAP|Ch\.?|Unit|UNIT|Lesson|LESSON)\s*\d+[:\s]*', '', clean_text, flags=re.IGNORECASE)
                                        clean_text = re.sub(r'^\d+[\.\)]\s*', '', clean_text)  # Remove "1. " or "1) "
                                        clean_text = re.sub(r'^\d+\.\d+[\.\)]\s*', '', clean_text)  # Remove "1.1. " or "1.1) "
                                        clean_text = clean_text.strip()
                                        
                                        # Remove trailing punctuation
                                        clean_text = re.sub(r'[:\-–—\.]+$', '', clean_text).strip()
                                        
                                        # Filter out common non-topic text
                                        skip_patterns = [
                                            r'^ncert', r'^national', r'^council', r'^textbook',
                                            r'^class\s+\d+', r'^page\s+\d+', r'^\d+$',
                                            r'^table\s+of\s+contents', r'^contents', r'^index',
                                            r'^preface', r'^acknowledg', r'^foreword',
                                            r'^appendix', r'^references', r'^bibliography'
                                        ]
                                        
                                        should_skip = False
                                        for pattern in skip_patterns:
                                            if re.match(pattern, clean_text, re.IGNORECASE):
                                                should_skip = True
                                                break
                                        
                                        # Skip if it's just a number, very short, or looks like a subsection
                                        if should_skip or len(clean_text) < 10 or clean_text.isdigit():
                                            continue
                                        
                                        # Skip if it looks like a subsection (has multiple dots like "1.1.2")
                                        if re.match(r'^\d+\.\d+\.\d+', clean_text):
                                            continue
                                        
                                        # Only add if it's a reasonable chapter/lesson name (10-80 chars)
                                        if 10 <= len(clean_text) <= 80:
                                            topics.add(clean_text)
                
                doc.close()
            except Exception as e:
                logger.warning(f"Error extracting topics from {pdf_path}: {e}")
                continue
        
        # Clean and deduplicate topics
        cleaned_topics = []
        seen_clean = set()
        
        for topic in topics:
            # Further cleaning
            clean = topic.strip()
            # Remove any leading numbers or dots
            clean = re.sub(r'^[\d\.\)\s]+', '', clean).strip()
            # Remove trailing dots, colons, dashes
            clean = re.sub(r'[:\-–—\.]+$', '', clean).strip()
            
            # Skip if too short or too long after cleaning
            if len(clean) < 10 or len(clean) > 80:
                continue
            
            # Skip if it contains question patterns
            is_question = any(re.search(pattern, clean, re.IGNORECASE) for pattern in question_patterns)
            if is_question:
                continue
            
            # Skip if it's a duplicate (case-insensitive)
            clean_lower = clean.lower()
            if clean_lower not in seen_clean:
                seen_clean.add(clean_lower)
                cleaned_topics.append(clean)
        
        # Sort topics (try to maintain numerical order if present, otherwise alphabetically)
        def sort_key(x):
            # Try to extract leading number for sorting
            num_match = re.match(r'^(\d+)', x)
            if num_match:
                return (0, int(num_match.group(1)))  # Sort by number first
            return (1, x.lower())  # Then alphabetically
        
        sorted_topics = sorted(cleaned_topics, key=sort_key)
        
        # Limit to 20 best topics (prefer longer, more complete chapter/lesson names)
        if len(sorted_topics) > 20:
            # Prefer topics that are longer and don't look truncated
            scored_topics = []
            for topic in sorted_topics:
                score = len(topic)
                # Penalize topics that end abruptly (likely truncated)
                if topic.endswith(('.', ',', ';', ':', '-', '–', '—')):
                    score -= 10
                # Bonus for topics that look like chapter names (start with capital, reasonable length)
                if re.match(r'^[A-Z]', topic) and 15 <= len(topic) <= 60:
                    score += 5
                scored_topics.append((score, topic))
            
            scored_topics.sort(reverse=True, key=lambda x: x[0])
            sorted_topics = [topic for _, topic in scored_topics[:20]]
        
        return sorted_topics
    
    def _is_lesson_plan_request(self, query: str) -> bool:
        """Detect if the user is asking for a lesson plan"""
        query_lower = query.lower().strip()
        
        lesson_plan_keywords = [
            'lesson plan', 'lessonplan', 'create lesson', 'generate lesson',
            'make lesson', 'prepare lesson', 'lesson for', 'teaching plan',
            'class plan', 'instructional plan', 'create lesson plan',
            'generate lesson plan', 'make lesson plan', 'prepare lesson plan'
        ]
        
        return any(keyword in query_lower for keyword in lesson_plan_keywords)
    
    def _extract_lesson_plan_params(self, query: str) -> Dict[str, Optional[Union[int, str]]]:
        """Extract class, subject, and topic from lesson plan request"""
        query_lower = query.lower()
        
        # Extract class level
        class_level = None
        class_match = re.search(r'\bclass\s*(\d+)\b', query_lower)
        if class_match:
            class_level = int(class_match.group(1))
        
        # Extract subject
        subject = None
        subjects = {
            'mathematics': ['math', 'mathematics', 'maths'],
            'science': ['science'],
            'physics': ['physics'],
            'chemistry': ['chemistry'],
            'biology': ['biology'],
            'botany': ['botany'],
            'zoology': ['zoology'],
            'english': ['english'],
            'hindi': ['hindi'],
            'social science': ['social', 'social science', 'history', 'geography', 'civics', 'economics'],
            'sanskrit': ['sanskrit'],
            'urdu': ['urdu']
        }
        
        for subj, keywords in subjects.items():
            if any(keyword in query_lower for keyword in keywords):
                subject = subj
                break
        
        # Extract topic/chapter (optional)
        topic = None
        
        # First, try to extract topic from the original query (preserve case for better matching)
        # Look for patterns like "on Electromagnetic Induction", "for topic X", "Maths-Algebra", etc.
        # Use the original query (not lowercased) to preserve proper capitalization
        topic_patterns = [
            # Pattern: Subject-Topic format (e.g., "Maths-Algebra", "Physics-Electromagnetic Induction")
            r'\b(?:math|maths|mathematics|physics|chemistry|biology|english|hindi|science)\s*-\s*([A-Z][A-Za-z\s]{2,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
            # Pattern: "on Electromagnetic Induction" - capture everything after "on" until end or stop words
            r'\bon\s+([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|create|generate|make|class|subject|chapter|$|,|\.))',
            # Pattern: "for Electromagnetic Induction" 
            r'\bfor\s+([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|on|create|generate|make|class|subject|chapter|$|,|\.))',
            # Pattern: "about Electromagnetic Induction"
            r'\babout\s+([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
            # Pattern: "topic: Electromagnetic Induction" or "topic Electromagnetic Induction"
            r'\btopic[:\s]+\s*([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
            # Pattern: "chapter: Electromagnetic Induction" or "chapter Electromagnetic Induction"
            r'\bchapter[:\s]+\s*([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|$|,|\.))',
            # Pattern: After dash/hyphen (e.g., "Class 12 Physics - Electromagnetic Induction")
            r'-\s+([A-Z][A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
        ]
        
        for pattern in topic_patterns:
            match = re.search(pattern, query, re.IGNORECASE)
            if match:
                topic = match.group(1).strip()
                # Remove trailing punctuation and stop words
                topic = re.sub(r'[.,;:]+$', '', topic).strip()
                topic = re.sub(r'\b(for|on|about|the|a|an|plan|lesson|create|generate|make|class|subject|chapter)\b$', '', topic, flags=re.IGNORECASE).strip()
                if topic and len(topic) > 2:
                    break
        
        # If not found with capitalized patterns, try lowercase patterns (for topics that might be lowercase)
        if not topic:
            topic_patterns_lower = [
                # Pattern: Subject-Topic format (e.g., "maths-algebra", "physics-electromagnetic induction")
                r'\b(?:math|maths|mathematics|physics|chemistry|biology|english|hindi|science)\s*-\s*([a-z][a-z\s]{2,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                r'\bon\s+([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|create|generate|make|class|subject|chapter|$|,|\.))',
                r'\bfor\s+([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|on|create|generate|make|class|subject|chapter|$|,|\.))',
                r'\babout\s+([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                r'\btopic[:\s]+\s*([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                r'\bchapter[:\s]+\s*([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|$|,|\.))',
                r'-\s+([a-z][a-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
            ]
            
            for pattern in topic_patterns_lower:
                match = re.search(pattern, query_lower)
                if match:
                    topic = match.group(1).strip()
                    # Capitalize first letter of each word for proper formatting
                    topic = topic.title()
                    # Remove trailing punctuation and stop words
                    topic = re.sub(r'[.,;:]+$', '', topic).strip()
                    topic = re.sub(r'\b(for|on|about|the|a|an|plan|lesson|create|generate|make|class|subject|chapter)\b$', '', topic, flags=re.IGNORECASE).strip()
                    if topic and len(topic) > 2:
                        break
        
        # If still no topic found, try to extract after subject name (more flexible)
        # Handle formats like "class 6 Maths-Algebra" where subject comes before dash
        if not topic:
            # Look for text after subject keywords with "on", "for", "about", or dash
            # Also handle "class X Subject-Topic" format
            subject_patterns = [
                # Pattern: "class 6 Maths-Algebra" - extract topic after subject and dash
                r'\bclass\s+\d+\s+(?:math|maths|mathematics|physics|chemistry|biology|english|hindi|science)\s*-\s*([A-Za-z\s]{2,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                # Pattern: "Subject-Topic" format (already handled above, but try again)
                r'\b(?:physics|chemistry|biology|mathematics|maths?|english|hindi|science)\s*-\s*([A-Za-z\s]{2,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                # Pattern: Subject followed by topic with space
                r'\b(?:physics|chemistry|biology|mathematics|maths?|english|hindi)\s+(?:on|for|about|-\s+)([A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|chapter|$|,|\.))',
                # Pattern: Subject class number followed by topic
                r'\b(?:physics|chemistry|biology|mathematics|maths?|english|hindi)\s+class\s+\d+\s+(?:on|for|about|-\s+)([A-Za-z\s]{3,80}?)(?:\s*(?:lesson|plan|for|on|create|generate|make|class|subject|$|,|\.))',
            ]
            for pattern in subject_patterns:
                match = re.search(pattern, query, re.IGNORECASE)
                if match:
                    topic = match.group(1).strip()
                    # Capitalize if it's all lowercase
                    if topic.islower():
                        topic = topic.title()
                    # Remove trailing punctuation and stop words
                    topic = re.sub(r'[.,;:]+$', '', topic).strip()
                    topic = re.sub(r'\b(for|on|about|the|a|an|plan|lesson|create|generate|make|class|subject)\b$', '', topic, flags=re.IGNORECASE).strip()
                    if topic and len(topic) > 2:
                        break
        
        return {
            'class_level': class_level,
            'subject': subject,
            'topic': topic if topic and len(topic) > 2 else None
        }
    
    async def _handle_lesson_plan_request(
        self,
        query: str,
        class_level: Optional[int],
        subject: Optional[str],
        topic: Optional[str]
    ) -> Dict:
        """Handle lesson plan requests - extract params, check for content, and generate or ask for missing info"""
        from services.lesson_planner import LessonPlanner
        
        # Extract parameters from query if not provided
        extracted = self._extract_lesson_plan_params(query)
        if not class_level:
            class_level = extracted['class_level']
        if not subject:
            subject = extracted['subject']
        if not topic:
            topic = extracted['topic']
            
            # Check if user is selecting a topic by number (e.g., "1", "topic 1")
            if not topic:
                query_lower = query.lower().strip()
                # Check if it's just a number (topic selection by number)
                topic_num_match = re.match(r'^(?:topic\s+)?(\d+)$', query_lower)
                if topic_num_match:
                    topic_num = int(topic_num_match.group(1))
                    # Re-extract topics to get the list
                    logger.info(f"User selected topic number {topic_num}, re-extracting topics")
                    topic_suggestions = self._extract_topics_from_pdfs(class_level, subject)
                    if topic_suggestions and 1 <= topic_num <= len(topic_suggestions):
                        topic = topic_suggestions[topic_num - 1]
                        logger.info(f"Selected topic: {topic}")
                    else:
                        return {
                            "answer": f"""📚 **Topic Selection Error**

I couldn't find topic number {topic_num} in the available topics.

**Please try:**
- Select a valid topic number from the list
- Or specify the topic name directly

**Example:**
- "Create lesson plan for topic 1"
- "Generate lesson plan for Chemical Reactions and Equations" """,
                            "metadata": {
                                "type": "lesson_plan_error",
                                "class_level": class_level,
                                "subject": subject,
                                "sources": []
                            }
                        }
                else:
                    # Check if query contains a topic name from previous suggestions
                    # This will be handled by the topic extraction in the query itself
                    pass
        
        # Check what's missing
        missing_params = []
        if not class_level:
            missing_params.append("**Class** (e.g., Class 10, Class 9)")
        if not subject:
            missing_params.append("**Subject** (e.g., Mathematics, Science, English)")
        
        # If required parameters are missing, ask the user
        if missing_params:
            missing_list = "\n".join([f"- {param}" for param in missing_params])
            return {
                "answer": f"""📚 **Lesson Plan Request**

To create a lesson plan, I need the following information:

{missing_list}

**Optional:**
- **Topic/Chapter** (e.g., "Quadratic Equations", "Chapter 4")

**Please provide:**
- The **Class** (1-12)
- The **Subject** (Mathematics, Science, English, Hindi, etc.)
- The **Topic/Chapter** (optional - if you want a specific topic)

**Example requests:**
- "Create a lesson plan for Class 10 Mathematics on Quadratic Equations"
- "Generate a lesson plan for Class 9 Science"
- "Make a lesson plan for Class 12 Physics on Electromagnetic Induction"

Once you provide these details, I'll search for the NCERT content for that class and subject and create a comprehensive lesson plan.""",
                "metadata": {
                    "type": "lesson_plan_request",
                    "missing_params": missing_params,
                    "sources": []
                }
            }
        
        # If topic is missing, extract topics from PDFs and suggest them
        if not topic:
            logger.info(f"📚 No topic provided. Extracting topics from PDFs for Class {class_level} {subject}")
            topic_suggestions = self._extract_topics_from_pdfs(class_level, subject)
            
            if topic_suggestions:
                suggestions_text = "\n".join([f"{i+1}. {topic}" for i, topic in enumerate(topic_suggestions)])
                return {
                    "answer": f"""📚 **Lesson Plan Request - Topic Selection**

I found NCERT content for **Class {class_level} {subject}**, but you haven't specified a topic.

**Please choose a topic from the following available topics extracted from the NCERT textbook:**

{suggestions_text}

**You can:**
- Reply with the topic number (e.g., "1" or "Topic 1")
- Reply with the topic name (e.g., "{topic_suggestions[0]}")
- Or specify a different topic if you have one in mind

**Example:**
- "Create lesson plan for {topic_suggestions[0]}"
- "Generate lesson plan for topic 1"
- "Make lesson plan for {topic_suggestions[0] if topic_suggestions else 'your chosen topic'}"

Once you select a topic, I'll create a comprehensive learning plan to help you learn that topic easily.""",
                    "metadata": {
                        "type": "lesson_plan_topic_selection",
                        "class_level": class_level,
                        "subject": subject,
                        "suggested_topics": topic_suggestions,
                        "sources": []
                    }
                }
        
        # Check if NCERT content exists for this class and subject
        # Use the topic as-is - let semantic search and LLM handle typos naturally
        logger.info(f"📚 Checking NCERT content for Class {class_level} {subject}{f' - Topic: {topic}' if topic else ''}")
        
        # Build search query with topic if provided
        # Use the original topic (preserve capitalization) for better matching
        # Semantic search will naturally handle typos and variations
        search_query = f"{subject} class {class_level}"
        if topic:
            search_query += f" {topic}"
        
        # Search with both class and subject filters, and topic if provided
        # Semantic search will naturally handle typos and variations in the topic
        relevant_docs = self.search(
            search_query, 
            k=15,  # Increased from 10 to get more relevant results
            class_level=class_level, 
            subject=subject, 
            topic=topic  # Use topic as-is, semantic search handles typos naturally
        )
        
        # If no results with topic, try without topic filter (but still filter by class and subject)
        if not relevant_docs and topic:
            logger.info(f"📚 No results with topic filter, trying broader search for Class {class_level} {subject}")
            search_query_broad = f"{subject} class {class_level}"
            relevant_docs = self.search(
                search_query_broad,
                k=15,
                class_level=class_level,
                subject=subject,
                topic=None  # Don't filter by topic, but still filter by class and subject
            )
        
        # If no content found, search across all classes and subjects to find where the topic exists
        if not relevant_docs:
            found_locations = []
            
            # If topic is specified, search across all classes and subjects to find where it exists
            if topic:
                logger.info(f"📚 Topic '{topic}' not found in Class {class_level} {subject}. Searching across all classes and subjects...")
                
                # Search across all classes (1-12) and all subjects
                all_subjects = ['mathematics', 'science', 'physics', 'chemistry', 'biology', 'english', 'hindi', 'social science']
                
                for search_class in range(1, 13):
                    for search_subject in all_subjects:
                        # Skip the already searched combination
                        if search_class == class_level and search_subject == subject:
                            continue
                        
                        # Search for the topic in this class-subject combination
                        search_query_cross = f"{search_subject} class {search_class} {topic}"
                        cross_docs = self.search(
                            search_query_cross,
                            k=5,
                            class_level=search_class,
                            subject=search_subject,
                            topic=topic
                        )
                        
                        if cross_docs:
                            # Found the topic in this class-subject
                            found_locations.append({
                                'class': search_class,
                                'subject': search_subject.title()
                            })
                            logger.info(f"✅ Found topic '{topic}' in Class {search_class} {search_subject}")
            
            # Build response message
            if found_locations:
                locations_text = "\n".join([
                    f"- **Class {loc['class']} {loc['subject']}" 
                    for loc in found_locations[:5]  # Limit to 5 locations
                ])
                
                if len(found_locations) > 5:
                    locations_text += f"\n- ... and {len(found_locations) - 5} more location(s)"
                
                return {
                    "answer": f"""📚 **Lesson Plan Request - Topic Not Found in Requested Class/Subject**

I couldn't find the topic **"{topic}"** in:
- **Class:** {class_level}
- **Subject:** {subject}

**However, I found this topic in the following NCERT classes and subjects:**

{locations_text}

**What this means:**
The topic **"{topic}"** is available in the NCERT syllabus for the classes and subjects listed above, but not in Class {class_level} {subject}.

**You can:**
- Request a lesson plan for one of the classes/subjects where the topic exists (e.g., "Create a lesson plan for Class {found_locations[0]['class']} {found_locations[0]['subject']} on {topic}")
- Request a lesson plan for Class {class_level} {subject} without specifying a topic to see available topics
- Check the NCERT syllabus to confirm the correct class and subject for this topic""",
                    "metadata": {
                        "type": "lesson_plan_topic_not_found",
                        "class_level": class_level,
                        "subject": subject,
                        "topic": topic,
                        "found_locations": found_locations,
                        "sources": []
                    }
                }
            else:
                # Topic not found anywhere
                return {
                    "answer": f"""📚 **Lesson Plan Request - Content Not Found**

I couldn't find NCERT content for:
- **Class:** {class_level}
- **Subject:** {subject}
{f"- **Topic:** {topic}" if topic else ""}

**I searched across all NCERT classes and subjects, but couldn't find this topic anywhere.**

**Possible reasons:**
- The NCERT content for this class and subject may not be processed yet
- The topic might not exist in the NCERT textbook
- There might be a spelling mismatch or the topic name might be different

**Please verify:**
- The class number is correct (1-12)
- The subject name is correct (e.g., "Mathematics" not "Maths", "Science" not "Sci")
- If you specified a topic, check if it exists in the NCERT textbook with a different name

**You can try:**
- Requesting without a specific topic: "Create a lesson plan for Class {class_level} {subject}"
- Checking the available NCERT books in the system
- Providing a different topic from the NCERT syllabus""",
                    "metadata": {
                        "type": "lesson_plan_error",
                        "class_level": class_level,
                        "subject": subject,
                        "topic": topic,
                        "sources": []
                    }
                }
        
        # Content found - generate lesson plan
        # Use topic as-is - LLM will understand and handle any typos naturally
        logger.info(f"📚 Found {len(relevant_docs)} NCERT documents. Generating lesson plan for Class {class_level} {subject}{f' - Topic: {topic}' if topic else ''}")
        try:
            lesson_planner = LessonPlanner()
            
            # Use topic as chapter if provided, otherwise use a default
            chapter = topic if topic else "General"
            
            # Generate lesson plan (default duration 50 minutes)
            # LLM will naturally understand and correct any typos in the topic
            lesson_plan = await lesson_planner.generate_lesson_plan(
                class_level=class_level,
                subject=subject,
                chapter=chapter,
                topic=topic or "General Topics",
                duration_minutes=50,
                learning_objectives=None
            )
            
            # Format the learning plan response
            display_topic = topic or "General Topics"
            response_text = f"""# 📚 Learning Plan: {lesson_plan.get('title', f'{display_topic} - Class {class_level} {subject}')}

**Class:** {class_level}  
**Subject:** {subject}  
**Topic:** {display_topic}  
**Duration:** {lesson_plan.get('duration', 50)} minutes

---

## **Overview**
{lesson_plan.get('overview', f'A comprehensive learning plan to help you learn {display_topic} easily and effectively.')}

---

## **Learning Objectives**
"""
            
            for obj in lesson_plan.get('learning_objectives', []):
                response_text += f"- {obj}\n"
            
            # Introduction
            intro = lesson_plan.get('introduction', {})
            if intro:
                response_text += f"\n---\n\n## **Getting Started** ({intro.get('duration', '5 minutes')})\n\n"
                for activity in intro.get('activities', []):
                    response_text += f"- {activity}\n"
            
            # Main learning activities
            main = lesson_plan.get('main_teaching_activities', {})
            if main:
                response_text += f"\n---\n\n## **Step-by-Step Learning Guide** ({main.get('duration', '30 minutes')})\n\n"
                response_text += "Follow these steps to learn this topic:\n\n"
                for activity in main.get('activities', []):
                    if isinstance(activity, dict):
                        response_text += f"- **{activity.get('time', '')}:** {activity.get('description', '')}\n"
                    else:
                        response_text += f"- {activity}\n"
            
            # Practice activities
            student = lesson_plan.get('student_activities', {})
            if student:
                response_text += f"\n---\n\n## **Practice Activities** ({student.get('duration', '15 minutes')})\n\n"
                response_text += "Practice these exercises to reinforce your learning:\n\n"
                for activity in student.get('activities', []):
                    if isinstance(activity, dict):
                        response_text += f"- **{activity.get('time', '')}:** {activity.get('description', '')}\n"
                    else:
                        response_text += f"- {activity}\n"
            
            # Self-assessment
            assessment = lesson_plan.get('assessment_questions', [])
            if assessment:
                response_text += f"\n---\n\n## **Self-Assessment Questions**\n\n"
                response_text += "Test your understanding with these questions:\n\n"
                for i, q in enumerate(assessment, 1):
                    response_text += f"{i}. {q}\n"
            
            # Additional practice
            homework = lesson_plan.get('homework_assignment', {})
            if homework:
                response_text += f"\n---\n\n## **Additional Practice**\n\n"
                response_text += f"{homework.get('description', '')}\n"
                if homework.get('due_date'):
                    response_text += f"\n**Recommended completion:** {homework.get('due_date')}\n"
            
            # NCERT References
            ncert_refs = lesson_plan.get('ncert_references', [])
            if ncert_refs:
                response_text += f"\n---\n\n## **NCERT References**\n\n"
                for ref in ncert_refs:
                    response_text += f"- {ref.get('book', 'NCERT Textbook')}, Chapter {ref.get('chapter', '')}, Page {ref.get('page', '')}\n"
            
            return {
                "answer": response_text,
                "metadata": {
                    "type": "lesson_plan",
                    "class_level": class_level,
                    "subject": subject,
                    "topic": topic,
                    "sources": ncert_refs
                }
            }
            
        except Exception as e:
            logger.error(f"Error generating lesson plan: {e}", exc_info=True)
            return {
                "answer": f"I apologize, but I encountered an error while generating the lesson plan. Please try again with the required information: Class, Subject, and optional Topic.",
                "metadata": {
                    "type": "error",
                    "sources": []
                }
            }
    
    def _is_question_paper_request(self, query: str) -> bool:
        """
        Detect if the user is requesting a question paper / sample paper / exam.
        Returns True if the query is asking for questions (not answers).
        """
        query_lower = query.lower().strip()
        
        # First, check if this is an answer key request - if so, it's NOT a question paper request
        answer_key_keywords = [
            'answer key', 'answerkey', 'generate answer key', 'create answer key',
            'get answer key', 'show answer key', 'provide answer key'
        ]
        if any(keyword in query_lower for keyword in answer_key_keywords):
            return False  # This is an answer key request, not a question paper request
        
        # Strong indicators of question paper requests
        question_paper_keywords = [
            'question paper', 'sample paper', 'exam paper', 'test paper',
            'practice paper', 'model paper', 'question set', 'mock test',
            'sample question', 'practice question', 'exam question',
            'generate question', 'create question', 'make question',
            'send question', 'give me question', 'prepare question',
            'questions for', 'paper for', 'test for'
        ]
        
        # Check if query contains question paper keywords
        for keyword in question_paper_keywords:
            if keyword in query_lower:
                return True
        
        # Additional pattern: "X marks" often indicates exam/paper request
        # But only if it's not about answer keys
        if 'marks' in query_lower and any(word in query_lower for word in ['question', 'paper', 'exam', 'test']):
            return True
        
        return False
    
    async def _generate_question_paper(
        self,
        query: str,
        class_level: Optional[int],
        subject: Optional[str],
        topic: Optional[str]
    ) -> Dict:
        """
        Generate a properly formatted question paper based on NCERT syllabus.
        Creates QUESTIONS, not answers.
        If required parameters are missing, ask the user for them.
        """
        
        # Extract marks information from query
        marks_match = re.search(r'(\d+)\s*marks?', query.lower())
        total_marks = int(marks_match.group(1)) if marks_match else None
        
        # Extract class from query if not provided
        if not class_level:
            class_match = re.search(r'\bclass\s*(\d+)\b', query.lower())
            if class_match:
                class_level = int(class_match.group(1))
        
        # Extract subject from query if not provided (common subjects)
        if not subject:
            query_lower = query.lower()
            subjects = {
                'mathematics': ['math', 'maths', 'mathematics'],
                'science': ['science'],
                'physics': ['physics'],
                'chemistry': ['chemistry'],
                'biology': ['biology'],
                'botany': ['botany'],
                'zoology': ['zoology'],
                'english': ['english'],
                'hindi': ['hindi'],
                'social science': ['social', 'social science', 'history', 'geography', 'civics', 'economics'],
                'sanskrit': ['sanskrit']
            }
            for subj, keywords in subjects.items():
                if any(keyword in query_lower for keyword in keywords):
                    subject = subj
                    break
        
        # Check if required parameters are missing
        missing_params = []
        if not class_level:
            missing_params.append("**Class** (e.g., Class 9, Class 10)")
        if not subject:
            missing_params.append("**Subject** (e.g., Mathematics, Science, English)")
        if not total_marks:
            missing_params.append("**Total Marks** (e.g., 50 marks, 100 marks)")
        
        # If parameters are missing, ask the user for them
        if missing_params:
            missing_list = "\n".join([f"- {param}" for param in missing_params])
            return {
                "answer": f"""📝 **Question Paper Generation**

To generate a proper question paper, I need the following information:

{missing_list}

**Please provide:**
- The **Class** (1-12)
- The **Subject** (Mathematics, Science, English, Hindi, Social Science, etc.)
- The **Total Marks** (e.g., 50, 80, 100 marks)

**Example requests:**
- "Generate a question paper for Class 10 Mathematics with 100 marks"
- "Create a 50 marks test paper for Class 9 Science"
- "Send me sample question paper for Class 12 English, 80 marks"

Once you provide these details, I'll generate a properly formatted NCERT question paper with:
- Multiple Choice Questions (MCQ)
- Short Answer Questions
- Long Answer Questions

All questions will be based on the NCERT syllabus for the specified class and subject.""",
                "metadata": {
                    "type": "question_paper_request",
                    "missing_params": missing_params,
                    "sources": []
                }
            }
        
        # Handle Science subject - split into multiple subjects
        science_subjects = ['physics', 'chemistry', 'biology', 'botany', 'zoology']
        is_science = subject and subject.lower() == 'science'
        
        if is_science:
            # For Science, search across all 5 subjects and mix questions
            all_docs = []
            for sci_subj in science_subjects:
                search_query = f"{sci_subj} {topic}" if topic else sci_subj
                docs = self.search(search_query, k=3, class_level=class_level, subject=sci_subj, topic=topic)
                # Tag each doc with its subject
                for doc in docs:
                    doc['science_subject'] = sci_subj
                all_docs.extend(docs)
            
            # Shuffle to mix subjects with randomization for variety
            import time
            random.seed(int(time.time() * 1000) % 1000000)  # Use timestamp for variety
            random.shuffle(all_docs)
            relevant_docs = all_docs[:15]  # Take top 15 from mixed results
        else:
            # For specific subjects, search with multiple diverse queries for variety
            import time
            random.seed(int(time.time() * 1000) % 1000000)  # Use timestamp for variety
            
            # Create multiple diverse search queries to get different content each time
            search_queries = []
            if topic:
                search_queries = [
                    f"{subject} {topic}",
                    f"{topic} {subject}",
                    f"{subject} concepts {topic}",
                    f"{topic} examples {subject}"
                ]
            else:
                search_queries = [
                    subject,
                    f"{subject} concepts",
                    f"{subject} topics",
                    f"{subject} syllabus"
                ]
            
            # Search with different queries and combine results
            all_relevant_docs = []
            for sq in search_queries[:3]:  # Use first 3 queries
                docs = self.search(sq, k=8, class_level=class_level, subject=subject, topic=topic)
                all_relevant_docs.extend(docs)
            
            # Remove duplicates based on text content
            seen_texts = set()
            unique_docs = []
            for doc in all_relevant_docs:
                text_hash = hashlib.md5(doc.get('text', '').encode()).hexdigest()[:16]
                if text_hash not in seen_texts:
                    seen_texts.add(text_hash)
                    unique_docs.append(doc)
            
            # Shuffle for variety and take top results
            random.shuffle(unique_docs)
            relevant_docs = unique_docs[:15] if len(unique_docs) >= 15 else unique_docs
            
            # If still not enough, do one more search with original query
            if len(relevant_docs) < 10:
                search_query = f"{subject} {topic}" if topic else subject if subject else "NCERT syllabus"
                additional_docs = self.search(search_query, k=10, class_level=class_level, subject=subject, topic=topic)
                for doc in additional_docs:
                    text_hash = hashlib.md5(doc.get('text', '').encode()).hexdigest()[:16]
                    if text_hash not in seen_texts:
                        seen_texts.add(text_hash)
                        relevant_docs.append(doc)
                        if len(relevant_docs) >= 15:
                            break
        
        # Build metadata string
        metadata_parts = []
        if class_level:
            metadata_parts.append(f"Class {class_level}")
        if subject:
            metadata_parts.append(subject)
        if topic:
            metadata_parts.append(f"Topic: {topic}")
        
        metadata_str = " | ".join(metadata_parts) if metadata_parts else "General NCERT"
        
        # Validate minimum marks to prevent zero-mark questions
        if total_marks < 20:
            return {
                "answer": f"""📝 **Question Paper Generation - Marks Too Low**

The requested total marks ({total_marks}) is too small to generate a proper question paper.

**Minimum Requirements:**
- At least **20 marks** are needed to create a balanced question paper
- Recommended: **50 marks or more** for a comprehensive paper

**Please request a larger question paper:**
- "Generate a question paper for Class {class_level} {subject} with 50 marks"
- "Create a 100 marks test paper for Class {class_level} {subject}"
- "Send me sample question paper for Class {class_level} {subject}, 80 marks"

**Why?**
- Question papers need multiple sections (MCQ, Short Answer, Long Answer)
- Each section requires a minimum number of questions
- Very small papers cannot be properly structured""",
                "metadata": {
                    "type": "question_paper_error",
                    "class_level": class_level,
                    "subject": subject,
                    "total_marks": total_marks,
                    "sources": []
                }
            }
        
        # Calculate marks distribution (ensuring whole numbers and exact total)
        # For papers under 100 marks: Limit MCQ to 10 or 15 maximum
        if total_marks < 100:
            # Use 10 MCQs for papers <= 50 marks, 15 MCQs for papers > 50 marks
            if total_marks <= 50:
                mcq_count = 10
            else:
                mcq_count = 15
            mcq_marks = mcq_count  # Each MCQ = 1 mark
        else:
            # For papers >= 100 marks, use 20% for MCQ (but cap at reasonable limit)
            mcq_marks = int(total_marks * 0.2)
            mcq_count = mcq_marks  # Each MCQ = 1 mark
            # Cap at 20 MCQs maximum even for very large papers
            if mcq_count > 20:
                mcq_count = 20
                mcq_marks = 20
        
        short_answer_total = int(total_marks * 0.3)  # 30% for Short Answer
        long_answer_total = total_marks - mcq_marks - short_answer_total  # Remaining for Long Answer
        
        # Short Answer: Create 6 questions, student answers 5
        short_answer_count = 6
        short_answer_marks_per_q = short_answer_total // 5  # Marks per question (student answers 5)
        short_answer_actual_total = short_answer_marks_per_q * 5  # Actual total for section B
        
        # Long Answer: Create 4 questions, student answers 3
        long_answer_count = 4
        # Calculate remaining marks after MCQ and Short Answer
        remaining_for_long = total_marks - mcq_marks - short_answer_actual_total
        long_answer_marks_per_q = remaining_for_long // 3  # Marks per question (student answers 3)
        long_answer_actual_total = long_answer_marks_per_q * 3  # Actual total for section C
        
        # Validate no zero marks
        if short_answer_marks_per_q <= 0 or long_answer_marks_per_q <= 0:
            return {
                "answer": f"""📝 **Question Paper Generation - Marks Distribution Error**

The requested total marks ({total_marks}) cannot be properly distributed across all sections.

**Problem:**
- With {total_marks} marks, some sections would have zero or negative marks per question
- This prevents creating a valid question paper structure

**Please request a larger question paper:**
- Minimum recommended: **50 marks**
- Better: **80-100 marks** for a comprehensive paper

**Example:**
- "Generate a question paper for Class {class_level} {subject} with 50 marks"
- "Create a 100 marks test paper for Class {class_level} {subject}" """,
                "metadata": {
                    "type": "question_paper_error",
                    "class_level": class_level,
                    "subject": subject,
                    "total_marks": total_marks,
                    "sources": []
                }
            }
        
        # Final verification - ensure exact match
        final_total = mcq_marks + short_answer_actual_total + long_answer_actual_total
        if final_total != total_marks:
            # Adjust long answer section to ensure exact match
            difference = total_marks - final_total
            # Distribute the difference across the 3 long answer questions
            # Calculate how much to add per question
            base_adjustment = difference // 3
            remainder = difference % 3
            
            # Update marks per question
            long_answer_marks_per_q = long_answer_marks_per_q + base_adjustment
            long_answer_actual_total = long_answer_marks_per_q * 3
            
            # If there's a remainder (1 or 2 marks), we'll note it in the prompt
            # The AI should make one question worth slightly more
            if remainder != 0:
                # Add remainder to total (one question will have +1 or +2 marks)
                long_answer_actual_total = long_answer_actual_total + remainder
        
        # Add randomization seed to prompt for variety
        import time
        variety_seed = int(time.time() * 1000) % 10000
        random.seed(variety_seed)
        
        # Shuffle context documents to get different content each time
        random.shuffle(relevant_docs)
        
        # Build context from shuffled NCERT content
        context_text = "\n\n".join([f"**Topic {i+1}:** {doc['text'][:300]}..." 
                                     for i, doc in enumerate(relevant_docs[:10])])
        
        prompt = f"""You are an expert NCERT exam paper setter. Create a PROPER QUESTION PAPER (not answers).

**CRITICAL INSTRUCTIONS:**
- Generate ONLY QUESTIONS (do NOT provide answers)
- Follow standard CBSE/NCERT exam paper format
- **TOTAL MARKS MUST BE EXACTLY {total_marks}** - Verify this!
- **Class:** {class_level}
- **Subject:** {subject if subject else "NCERT"}
- **STRICT REQUIREMENT:** Generate DIFFERENT and UNIQUE questions. Do NOT repeat questions from previous papers.
- **Variety:** Use diverse topics, concepts, and question types. Ensure each question is distinct.
- **SOURCE RESTRICTION:** Generate questions ONLY from the NCERT content provided below for Class {class_level} {subject}. Do NOT use content from other classes or subjects.
- {metadata_str}

**MANDATORY: QUESTION CONTENT FOCUS (APPLIES TO ALL SUBJECTS)**
- **ONLY generate questions from ACTUAL LEARNING CONTENT in the provided NCERT context:** concepts, formulas, definitions, problems, examples, scientific facts, historical events, literary analysis, mathematical calculations, stories, poems, chapters
- **STRICT SUBJECT RESTRICTION:**
  - **This is a {subject} question paper - ALL questions MUST be about {subject} topics ONLY**
  - **DO NOT generate questions from other subjects** (e.g., if this is Chemistry, do NOT include Biology or Physics questions)
  - **Specific Examples of Prohibited Cross-Subject Questions:**
    - **If {subject} is Chemistry:** DO NOT include Biology questions (heart, cells, respiration, photosynthesis, organs, etc.) or Physics questions (mechanics, electricity, motion, etc.)
    - **If {subject} is Physics:** DO NOT include Chemistry questions (reactions, compounds, elements, periodic table, etc.) or Biology questions (cells, organs, respiration, etc.)
    - **If {subject} is Biology:** DO NOT include Chemistry questions (reactions, compounds, etc.) or Physics questions (mechanics, electricity, etc.)
    - **If {subject} is Botany or Zoology:** DO NOT include Chemistry or Physics questions
  - **ONLY generate questions relevant to {subject}** from the provided NCERT Class {class_level} {subject} content
- **STRICTLY PROHIBITED - DO NOT generate questions about:**
  - Book authors, writers, or contributors
  - Publication year, edition, or book metadata
  - Book names or publisher information
  - Educational policies (NEP 2020, government policies, curriculum structure)
  - Any information about the book itself rather than its content
  - Stories, poems, chapters, or content NOT in the NCERT textbook for Class {class_level} {subject}
  - Made-up or fictional content not found in the NCERT textbook
  - Content from other classes or subjects
  - **Topics from other subjects** (e.g., Biology topics in Chemistry paper, Physics topics in Biology paper)
- **Generate EXAM-RELEVANT questions** that test what students actually learn and what appears in real exams
- **CRITICAL VERIFICATION:** 
  - Before generating a question, VERIFY the content exists in the provided NCERT context below
  - Only use stories, poems, chapters, topics, and concepts that are ACTUALLY mentioned in the NCERT content provided
  - If a story/poem/chapter/topic is NOT in the provided context, DO NOT generate questions about it
  - All questions MUST be based on the NCERT Class {class_level} {subject} textbook content provided
- **DIVERSITY REQUIREMENT:**
  - Cover DIFFERENT chapters/lessons/topics/concepts, not just one story, poem, or concept repeatedly
  - Distribute questions across multiple chapters, lessons, and topics from the NCERT textbook
  - Ensure variety: mix different types of questions (conceptual, numerical, application-based, analytical)

**Marks Distribution (MUST ADD UP TO {total_marks}):**
- Section A (MCQ): {mcq_marks} marks
- Section B (Short Answer): {short_answer_actual_total} marks
- Section C (Long Answer): {long_answer_actual_total} marks
- **TOTAL: {mcq_marks + short_answer_actual_total + long_answer_actual_total} marks**

**Required Format (STRUCTURED AND PROFESSIONAL):**

---

# **{subject.upper() if subject else "NCERT"} EXAMINATION PAPER**

**Class:** {class_level if class_level else "N/A"}  
**Time:** 3 Hours  
**Maximum Marks:** {total_marks}

---

## **GENERAL INSTRUCTIONS**

1. All questions are compulsory.
2. Read each question carefully before answering.
3. Marks are indicated against each question.
4. Write your answers clearly and legibly.
5. Use blue or black ink only.

---

## **SECTION A: MULTIPLE CHOICE QUESTIONS**
### **({mcq_marks} marks)**

**Instructions:**
- Answer ALL questions.
- Each question carries **1 mark**.
- Choose the correct option and write the corresponding letter (A, B, C, or D) in your answer sheet.

---

**You MUST create exactly {mcq_count} MCQ questions (numbered 1 to {mcq_count}).**

**Format Requirements (STRICT - Follow this exact structure):**
- Each question must be clearly numbered (1, 2, 3, etc.)
- Write the question text on the same line as the number
- Each question must have exactly 4 options labeled A, B, C, D
- Each option must be on a separate line
- Options should start with the letter followed by a closing parenthesis: A), B), C), D)
- Use proper spacing: One blank line between questions
- Use clear, unambiguous language
- Ensure only one correct answer per question
- For mathematical expressions, use LaTeX format: $equation$ for inline or $$equation$$ for display

**CRITICAL: QUESTION CONTENT REQUIREMENTS:**
- **ONLY generate questions from actual NCERT book CONTENT** - concepts, topics, formulas, definitions, examples, problems
- **DO NOT generate questions about:**
  - Book authors, writers, or contributors
  - Publication year or edition information
  - Book names or publication details
  - Educational policies (NEP 2020, government policies, etc.)
  - Curriculum structure or syllabus organization
  - Publisher information
  - Any metadata about the book itself
- **Focus on EXAM-RELEVANT questions that test:**
  - Understanding of concepts and principles
  - Application of formulas and methods
  - Problem-solving skills
  - Definitions and terminology
  - Scientific facts and theories
  - Mathematical calculations and reasoning
  - Historical events and dates (from content, not book metadata)
  - Literary analysis (for language subjects)
- **Generate questions that students would actually see in exams**

**EXACT Format Structure (MANDATORY):**

1. What is the degree of the polynomial (x^3 - 4x + 5)?

A) 1
B) 2
C) 3
D) 4

2. The common difference of an arithmetic progression with first term 7 and fifth term 19 is:

A) 6
B) 5
C) 4
D) 3

3. In a circle, the area of a sector with angle (θ°) and radius r is given by:

A) $\\frac{{\\pi r^2 \\theta}}{{180}}$
B) $\\frac{{\\pi r^2 \\theta}}{{360}}$
C) $\\frac{{\\pi r \\theta}}{{180}}$
D) $\\frac{{r^2 \\theta}}{{360}}$

**CRITICAL FORMATTING RULES:**
- Question number and text on same line (e.g., "1. Question text here?")
- Options A, B, C, D each on separate lines
- One blank line between each question
- No extra spacing within options
- Use this exact format for ALL {mcq_count} questions

**Now generate all {mcq_count} questions following this EXACT structured format.**

---

## **SECTION B: SHORT ANSWER QUESTIONS**
### **({short_answer_actual_total} marks)**

**Instructions:**
- Answer ANY **5 questions** out of the 6 provided.
- Each question carries **{short_answer_marks_per_q} marks**.
- Write brief, to-the-point answers.
- Total marks for this section: **5 questions × {short_answer_marks_per_q} marks = {short_answer_actual_total} marks**

---

**You MUST create exactly {short_answer_count} short answer questions (numbered 1 to {short_answer_count}).**

**Format Requirements:**
- Each question must be clearly numbered.
- Include the marks allocation: **[{short_answer_marks_per_q} marks]** after each question.
- Questions should require concise answers (2-3 sentences or brief explanations).
- Use clear, specific language.

**CRITICAL: QUESTION CONTENT REQUIREMENTS:**
- **ONLY generate questions from actual NCERT book CONTENT** - concepts, topics, formulas, definitions, examples, problems
- **DO NOT generate questions about:** Book authors, publication year, book names, educational policies (NEP 2020, etc.), or any book metadata
- **Focus on EXAM-RELEVANT questions** that test understanding, application, problem-solving, definitions, scientific facts, mathematical calculations, historical events, and literary content

**Example Format:**
```
1. Explain the process of photosynthesis in plants. [{short_answer_marks_per_q} marks]

2. Define the term 'ecosystem' and give one example. [{short_answer_marks_per_q} marks]
```

**Now generate all {short_answer_count} questions following this exact structured format.**

---

## **SECTION C: LONG ANSWER QUESTIONS**
### **({long_answer_actual_total} marks)**

**Instructions:**
- Answer ANY **3 questions** out of the 4 provided.
- Each question carries **{long_answer_marks_per_q} marks**.
- Write detailed, comprehensive answers with proper structure.
- Total marks for this section: **{long_answer_actual_total} marks**

---

**You MUST create exactly {long_answer_count} long answer questions (numbered 1 to {long_answer_count}).**

**Format Requirements:**
- Each question must be clearly numbered.
- Include the marks allocation: **[{long_answer_marks_per_q} marks]** after each question.
- Questions should require detailed answers with explanations, examples, diagrams (if applicable), and proper structure.
- Use clear, comprehensive language.
- **IMPORTANT:** Ensure the total marks for Section C add up to exactly {long_answer_actual_total} marks.

**CRITICAL: QUESTION CONTENT REQUIREMENTS:**
- **ONLY generate questions from actual NCERT book CONTENT** - concepts, topics, formulas, definitions, examples, problems
- **DO NOT generate questions about:** Book authors, publication year, book names, educational policies (NEP 2020, etc.), or any book metadata
- **Focus on EXAM-RELEVANT questions** that test understanding, application, problem-solving, definitions, scientific facts, mathematical calculations, historical events, and literary content

**Example Format:**
```
1. Describe the structure and functions of the human heart. Include a labeled diagram and explain the blood circulation process. [{long_answer_marks_per_q} marks]

2. Explain the process of cellular respiration. Discuss both aerobic and anaerobic respiration with examples. [{long_answer_marks_per_q} marks]
```

**Note:** If {long_answer_actual_total} is not divisible by 3, adjust marks so 3 questions total exactly {long_answer_actual_total} marks.

**Now generate all {long_answer_count} questions following this exact structured format.**

---

---

**IMPORTANT GUIDELINES:**
- Questions should be based ONLY on NCERT syllabus for Class {class_level} {subject}
- **STRICT:** Generate questions ONLY from the provided NCERT content context above
- **DO NOT** create questions from other classes or subjects
- **Variety is CRITICAL:** Generate DIFFERENT questions each time. Avoid repetition.
- Mix difficulty levels (easy, medium, hard)
- Include variety: conceptual, numerical, diagram-based, application-based
- Use clear, unambiguous language
- Ensure questions test understanding, not just memory
- **CRITICAL: VERIFY TOTAL MARKS**

**QUESTION CONTENT RESTRICTIONS (MANDATORY):**
- **NEVER ask about:** Book authors, publication year, book names, publishers, educational policies (NEP 2020, etc.), curriculum structure, or any book metadata
- **ONLY ask about:** Concepts, formulas, definitions, problems, examples, scientific facts, historical events, literary content, mathematical calculations - actual LEARNING CONTENT
- **Focus on EXAM-RELEVANT questions** that test student knowledge of the subject matter
- **Examples of BAD questions to AVOID:**
  - "Who wrote this book?" ❌
  - "What is the publication year?" ❌
  - "What does NEP 2020 stand for?" ❌
  - "What is the name of this textbook?" ❌
- **Examples of GOOD questions to GENERATE:**
  - "What is the formula for area of a circle?" ✅
  - "Explain the process of photosynthesis." ✅
  - "Calculate the value of x in the equation..." ✅
  - "What is the main theme of the poem?" ✅
  - Section A: {mcq_marks} marks ({mcq_count} questions × 1 mark)
  - Section B: {short_answer_actual_total} marks (5 questions × {short_answer_marks_per_q} marks)
  - Section C: {long_answer_actual_total} marks (3 questions × {long_answer_marks_per_q} marks)
  - **TOTAL MUST BE EXACTLY: {mcq_marks + short_answer_actual_total + long_answer_actual_total} marks**
- **Mathematical equations formatting:** For Mathematics and Science questions with equations:
  - Use LaTeX syntax with proper delimiters: $equation$ for inline or $$equation$$ for display
  - Examples: $x^2 + y^2 = r^2$ for inline, $$a = sqrt(3^2 + 4^2) = 5$$ for display
  - Always format ALL mathematical expressions, formulas, fractions, roots, and symbols properly

{f'''**SPECIAL INSTRUCTIONS FOR SCIENCE QUESTION PAPER:**
- This is a **Science** question paper, which should include questions from ALL of these subjects:
  - **Physics** (approximately {mcq_count // 5} MCQ, {short_answer_count // 5} short answer, {long_answer_count // 5} long answer)
  - **Chemistry** (approximately {mcq_count // 5} MCQ, {short_answer_count // 5} short answer, {long_answer_count // 5} long answer)
  - **Biology** (approximately {mcq_count // 5} MCQ, {short_answer_count // 5} short answer, {long_answer_count // 5} long answer)
  - **Botany** (approximately {mcq_count // 5} MCQ, {short_answer_count // 5} short answer, {long_answer_count // 5} long answer)
  - **Zoology** (approximately {mcq_count // 5} MCQ, {short_answer_count // 5} short answer, {long_answer_count // 5} long answer)
- **Distribute questions EQUALLY across all 5 subjects** (Physics, Chemistry, Biology, Botany, Zoology)
- Mix questions from different subjects throughout each section (don't group all Physics together)
- Ensure balanced coverage of all science subjects''' if is_science else ''}

{f'''**SUBJECT-SPECIFIC INSTRUCTIONS FOR {subject.upper()}:**
- This is a **{subject}** question paper for Class {class_level}
- **CRITICAL:** Generate questions ONLY from ACTUAL NCERT {subject} textbook content provided in the context above
- **STRICT SUBJECT ENFORCEMENT:**
  - **ALL questions MUST be about {subject} topics ONLY**
  - **DO NOT include questions from other subjects** (Physics, Biology, Botany, Zoology, etc.)
  - **Examples of what NOT to include:**
    - If {subject} is Chemistry: DO NOT include Biology questions (heart, cells, respiration, etc.) or Physics questions (mechanics, electricity, etc.)
    - If {subject} is Physics: DO NOT include Chemistry questions (reactions, compounds, etc.) or Biology questions
    - If {subject} is Biology: DO NOT include Chemistry questions (reactions, compounds, etc.) or Physics questions (mechanics, etc.)
    - If {subject} is Botany or Zoology: DO NOT include Chemistry or Physics questions
- **VERIFICATION REQUIRED:**
  - Before generating a question, VERIFY the content exists in the provided NCERT context above
  - Only use chapters, topics, stories, poems, concepts that are ACTUALLY mentioned in the NCERT {subject} content provided
  - If content is not in the provided context, DO NOT generate questions about it
  - Verify each question is about {subject} topics, not other subjects
- **DIVERSITY REQUIREMENT:**
  - Cover DIFFERENT chapters/lessons/topics, not just one chapter or topic repeatedly
  - Distribute questions across multiple chapters and topics from the NCERT Class {class_level} {subject} textbook
  - Ensure variety: mix different types of questions appropriate for {subject}''' if subject else ''}

**NCERT Content Reference (Use ONLY this content for generating questions):**

**🚨 CRITICAL REMINDER:**
- The content below is from NCERT Class {class_level} {subject} textbook
- Generate questions ONLY from this provided {subject} content
- **STRICT SUBJECT FILTERING:** ALL questions MUST be about {subject} topics ONLY
- **DO NOT create questions about:**
  - Content NOT mentioned in the text below
  - Topics from other subjects (e.g., Biology topics if this is Chemistry, Physics topics if this is Biology, etc.)
  - Any content that is not from the NCERT Class {class_level} {subject} textbook
- Verify each question's content exists in the provided NCERT {subject} context
- Cover different chapters/topics from the provided {subject} content, not just one repeatedly
{context_text}

**IMPORTANT GUIDELINES:**
- Questions should be based ONLY on NCERT syllabus for Class {class_level} {subject}
- **STRICT:** Generate questions ONLY from the provided NCERT content context above
- **DO NOT** create questions from other classes or subjects
- **Variety is CRITICAL:** Generate DIFFERENT questions each time. Avoid repetition.
- Mix difficulty levels (easy, medium, hard)
- Include variety: conceptual, numerical, diagram-based, application-based
- Use clear, unambiguous language
- Ensure questions test understanding, not just memory

---

## **STRUCTURED OUTPUT REQUIREMENTS:**

**CRITICAL FORMATTING RULES:**
1. Use clear section headers with `##` for major sections (SECTION A, SECTION B, SECTION C)
2. Use `###` for subsections and instructions
3. Use proper spacing between questions (blank line between each question)
4. Use consistent numbering (1, 2, 3... for all sections)
5. Use markdown formatting for emphasis: **bold** for important terms, marks, and instructions
6. Use horizontal rules (`---`) to separate major sections
7. Ensure proper alignment and readability
8. Format MCQ options with clear indentation and spacing

**CRITICAL REQUIREMENTS:**
1. **Generate ALL questions** - Do not stop mid-way. Complete all sections.
2. **Ensure the total marks add up to exactly {total_marks}**
3. **Do NOT provide answers - only questions**
4. **Use the structured format above** - Follow the exact formatting with headers, spacing, and clear organization
5. **End with "---" or "End of Question Paper"** to indicate completion
6. **Generate the FULL question paper** - all {mcq_count} MCQ questions, all {short_answer_count} short answer questions, and all {long_answer_count} long answer questions

**IMPORTANT: Generate the complete, well-structured question paper. Do not truncate or stop early.**
"""
        
        try:
            response = await anyio.to_thread.run_sync(
                lambda: self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": f"You are an expert NCERT examination paper setter. Generate QUESTIONS ONLY (no answers). Follow CBSE exam paper format strictly. Generate DIFFERENT and UNIQUE questions each time. Use ONLY the provided NCERT content for Class {class_level} {subject}. CRITICAL: ALL questions MUST be about {subject} topics ONLY - DO NOT include questions from other subjects (Physics, Biology, etc.). NEVER generate questions about book authors, publication year, book names, publishers, or educational policies (NEP 2020, etc.). ONLY generate questions about actual {subject} learning content that exists in the provided NCERT context. VERIFY content exists and is about {subject} before generating questions. Cover different chapters/topics, not just one repeatedly."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.7,
                    max_tokens=2000  # Question paper generation
                )
            )
            
            question_paper = response.choices[0].message.content.strip()
            
            # Check if response was truncated
            finish_reason = getattr(response.choices[0], 'finish_reason', None)
            if finish_reason == 'length':
                logger.warning("Question paper response was truncated due to token limit!")
                # Try to append a note if truncated
                if not question_paper.endswith("---") and not question_paper.endswith("**"):
                    question_paper += "\n\n---\n\n**Note: Response was truncated. Please regenerate with higher token limit.**"
            
            # Verify the question paper is complete (should end with proper closing)
            if not question_paper.endswith("---") and "End of Question Paper" not in question_paper:
                # Check if it looks incomplete
                if question_paper.count("**SECTION") < 3:
                    logger.warning(f"Question paper appears incomplete - only {question_paper.count('**SECTION')} sections found")
            
            # Add answer key generation button at the end
            answer_key_button = """

---

**📋 Generate Answer Key**

Click the button below to generate an answer key with key points and keywords for evaluating student answer sheets:

**[Generate Answer Key](#generate-answer-key)**

*The answer key will include:*
- ✅ Correct answers for MCQs with explanations
- ✅ Key points and keywords for short answer questions
- ✅ Essential points and concepts for long answer questions
- ✅ Easy-to-check format for quick evaluation

---
"""
            
            # Append the button to the question paper
            question_paper_with_button = question_paper + answer_key_button
            
            return {
                "answer": question_paper_with_button,
                "metadata": {
                    "type": "question_paper",
                    "marks": total_marks,
                    "class": class_level,
                    "subject": subject,
                    "topic": topic,
                    "sources": [{"id": i+1, "book_name": doc['book_name'], "chapter": doc['chapter'], "page": doc['page']} 
                               for i, doc in enumerate(relevant_docs[:5])],
                    "has_answer_key_button": True  # Flag to help frontend detect this
                }
            }
        
        except Exception as e:
            return {
                "answer": f"❌ Failed to generate question paper: {str(e)}",
                "metadata": {
                    "type": "error",
                    "sources": []
                }
            }
    
    async def get_response(self, query: str, user_role: str, session_id: int, class_level: Optional[int] = None, subject: Optional[str] = None, topic: Optional[str] = None) -> Dict:
        """Get AI response with RAG"""
        
        # Get conversation history for context
        conversation_context = self._get_conversation_history(session_id)
        
        # 🚨 CRITICAL: Check for answer key request FIRST (before question paper detection)
        # This prevents "generate answer key" from being detected as "question paper" request
        is_answer_key = self._is_answer_key_request(query, conversation_context)
        
        # If it's an answer key request, handle it immediately
        if is_answer_key:
            logger.info(f"📋 Detected answer key request: {query}")
            # Get the most recent assistant message that contains a question paper
            try:
                from db.session import SessionLocal
                from db.models import ChatMessage
                db = SessionLocal()
                
                # Get all assistant messages in reverse chronological order
                assistant_messages = db.query(ChatMessage).filter(
                    ChatMessage.session_id == session_id,
                    ChatMessage.role == "assistant"
                ).order_by(ChatMessage.created_at.desc()).all()
                
                # Find the most recent message that contains a question paper
                question_paper_content = None
                for msg in assistant_messages:
                    content_lower = msg.content.lower()
                    # Check if this message contains a question paper
                    if ('section a:' in content_lower or 
                        'examination paper' in content_lower or 
                        'multiple choice questions' in content_lower or
                        'question paper' in content_lower):
                        question_paper_content = msg.content
                        logger.info(f"✅ Found question paper in message ID {msg.id}")
                        break
                
                db.close()
                
                if question_paper_content:
                    # Use the found question paper
                    conversation_context = f"Assistant: {question_paper_content}"
                else:
                    # Fallback: use conversation history
                    logger.warning("No question paper found in recent messages, using conversation history")
                    conversation_context = self._get_conversation_history(session_id, num_messages=10, truncate=False)
                
                return await self._handle_answer_key_request(
                    query=query,
                    conversation_context=conversation_context,
                    class_level=class_level,
                    subject=subject
                )
            except Exception as e:
                logger.error(f"Error retrieving question paper: {e}", exc_info=True)
                # Fallback to conversation history
                conversation_context = self._get_conversation_history(session_id, num_messages=10, truncate=False)
                return await self._handle_answer_key_request(
                    query=query,
                    conversation_context=conversation_context,
                    class_level=class_level,
                    subject=subject
                )
        
        # 🚨 Check if this is a LESSON PLAN REQUEST (after answer key check, before question paper)
        is_lesson_plan = self._is_lesson_plan_request(query)
        
        if is_lesson_plan:
            logger.info(f"📚 Detected lesson plan request: {query}")
            return await self._handle_lesson_plan_request(
                query=query,
                class_level=class_level,
                subject=subject,
                topic=topic
            )
        
        # Check if this is a conversational message (pass conversation context to detect acknowledgments)
        is_conversational = self._is_conversational_message(query, conversation_context)
        
        # 🚨 Check if this is a QUESTION PAPER REQUEST (after answer key check)
        is_question_paper_request = self._is_question_paper_request(query)
        
        # Also check if previous message was asking for question paper details
        if conversation_context:
            prev_was_question_paper_request = "question paper generation" in conversation_context.lower() or "missing_params" in conversation_context.lower()
            if prev_was_question_paper_request:
                is_question_paper_request = True
        
        if is_question_paper_request:
            logger.info(f"📝 Detected question paper request: {query}")
            return await self._generate_question_paper(
                query=query,
                class_level=class_level,
                subject=subject,
                topic=topic
                )
        
        # 🚨 NEW: Check if this is a follow-up question
        is_follow_up = self._is_follow_up_question(query, conversation_context)
        
        # If it's a follow-up question, handle it WITHOUT RAG search
        if is_follow_up and conversation_context:
            logger.info(f"🔄 Detected follow-up question: {query}")
            return await self._handle_follow_up_question(
                query=query,
                conversation_context=conversation_context,
                class_level=class_level,
                subject=subject
            )
        
        # Handle translation-specific requests before RAG
        translation_info = self._is_translation_request(query)
        if translation_info:
            return await self._handle_translation_request(
                phrase=translation_info["phrase"],
                target_language=translation_info["language"]
            )

        # Extract keywords from query for better search
        search_query = self._extract_keywords(query)
        
        # Build context string for conversational responses
        context_parts = []
        if class_level:
            context_parts.append(f"Class {class_level}")
        if subject:
            context_parts.append(subject)
        if topic:
            context_parts.append(topic)
        context_str = " in " + ", ".join(context_parts) if context_parts else ""
        
        if is_conversational:
            # Let AI generate natural conversational responses
            # Build context about what they're studying
            context_info = []
            if class_level:
                context_info.append(f"Class {class_level}")
            if subject:
                context_info.append(subject)
            if topic:
                context_info.append(topic)
            
            context_str = ", ".join(context_info) if context_info else "NCERT studies"
            
            # Let AI generate a natural, context-aware response
            # Include conversation context to understand if this is an acknowledgment
            context_info_text = ""
            if conversation_context:
                context_info_text = f"\n\nPrevious conversation:\n{conversation_context}\n\nBased on the conversation above, if the student is acknowledging or appreciating your previous answer, respond naturally and graciously. Do NOT re-explain the topic - just acknowledge their thanks briefly."
            
            conversational_prompt = f"""You are a friendly NCERT AI tutor. The student said: "{query}"

Context: The student is currently studying {context_str}.{context_info_text}

**IMPORTANT:**
- If the student is acknowledging, appreciating, or thanking you for a previous answer, respond naturally and graciously (e.g., "You're welcome!", "Glad I could help!", "Happy to assist!"). Keep it brief (1-2 sentences). Do NOT re-explain the topic.
- If they're greeting you, greet them back warmly and mention what they're studying.
- If they're saying goodbye, respond warmly.
- Be natural, friendly, and helpful. Use an emoji if appropriate (but don't overuse them)."""
            
            try:
                response = await anyio.to_thread.run_sync(
                    lambda: self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You are a friendly, encouraging NCERT tutor. Keep responses brief and warm."},
                        {"role": "user", "content": conversational_prompt}
                    ],
                    temperature=0.8,
                        max_tokens=256  # Short conversational responses
                    )
                )
                
                answer = response.choices[0].message.content.strip()
            except Exception:
                # Fallback if AI fails
                answer = f"Hello! 👋 I'm your NCERT AI tutor. How can I help you with {context_str} today?"
            
            return {
                "answer": answer,
                "metadata": {
                    "sources": []
                }
            }
        
        # For educational queries, proceed with RAG
        # Let AI determine if it's general or specific - just use flexible search
        query_lower = query.lower()
        
        # Simple heuristic: short questions are likely general
        is_general_concept = len(query_lower.split()) <= 6
        
        # Early exit: Very simple queries (1-3 words) can use faster path
        is_very_simple = len(query_lower.split()) <= 3
        
        # Optimized search k: use more documents for better context (ChatGPT-like quality)
        search_k = 12 if (subject or topic) else 8  # Increased for more comprehensive context
        
        # Search strategy: For general concepts, prioritize subject-level search
        # For specific questions, try topic first, then broaden
        
        # Optimized search strategy: reduce redundant searches
        if is_general_concept and topic:
            # For general concepts, search by subject first (topic is just context)
            relevant_docs = self.search(search_query, k=search_k * 2, class_level=class_level, subject=subject, topic=None)  # Reduced from 3x
            
            # Only try broader search if no good results
            if not relevant_docs or (relevant_docs and relevant_docs[0].get('score', float('inf')) > 200):
                relevant_docs = self.search(search_query, k=search_k * 3, class_level=class_level, subject=None, topic=None)  # Reduced from 4x
        else:
            # For specific questions, try with topic filter first
            relevant_docs = self.search(search_query, k=search_k, class_level=class_level, subject=subject, topic=topic)
            
            # Only try broader searches if needed (optimized thresholds)
            if not relevant_docs or (relevant_docs and relevant_docs[0].get('score', float('inf')) > 150):
                if topic:
                    relevant_docs = self.search(search_query, k=int(search_k * 1.5), class_level=class_level, subject=subject, topic=None)  # Reduced from 2x
            
            # Final fallback only if still no results
            if not relevant_docs or (relevant_docs and relevant_docs[0].get('score', float('inf')) > 200):
                relevant_docs = self.search(search_query, k=int(search_k * 1.5), class_level=class_level, subject=None, topic=None)  # Reduced from 2x
        
        # Only use RAG if we found relevant documents
        # Use a more lenient score threshold, especially for general concepts
        # For general concepts, be more lenient with matching scores
        score_threshold = 200 if is_general_concept else 100
        
        # Check if we have any reasonable matches
        has_reasonable_match = relevant_docs and len(relevant_docs) > 0 and relevant_docs[0].get('score', float('inf')) <= score_threshold
        
        if not has_reasonable_match:
            return await self._generate_general_concept_answer(
                query=query,
                class_level=class_level,
                subject=subject,
                conversation_context=conversation_context
            )
        
        # Build context from relevant documents with numbered citations
        # Create unique sources list
        sources_list = []
        seen_sources = {}
        
        for doc in relevant_docs:
            source_key = f"{doc['book_name']}_Chapter{doc['chapter']}_Page{doc['page']}"
            if source_key not in seen_sources:
                seen_sources[source_key] = len(sources_list) + 1
                sources_list.append({
                    "id": len(sources_list) + 1,
                    "book_name": doc['book_name'],
                    "chapter": doc['chapter'],
                    "page": doc['page'],
                    "chapter_name": doc.get('chapter_name', f"Chapter {doc['chapter']}")
                })
        
        # Build context with citation numbers - use more context for better responses
        context_parts = []
        max_context_length = 4000  # Increased from 2000 for more comprehensive context
        current_length = 0
        
        for doc in relevant_docs:
            source_key = f"{doc['book_name']}_Chapter{doc['chapter']}_Page{doc['page']}"
            citation_num = seen_sources[source_key]
            
            # Include more text per chunk for better context (increased from 500 to 800)
            doc_text = doc['text']
            if len(doc_text) > 800:
                # Try to truncate at sentence boundary for better context
                truncated = doc_text[:800]
                last_period = truncated.rfind('.')
                if last_period > 600:  # Only truncate at sentence if reasonable
                    doc_text = truncated[:last_period + 1]
                else:
                    doc_text = truncated + "..."
            
            # Add source information for better context
            chapter_name = doc.get('chapter_name', f"Chapter {doc['chapter']}")
            context_part = f"[Source {citation_num}] {doc['book_name']}, {chapter_name}, Page {doc['page']}\n{doc_text}"
            
            # Stop if we've reached max context length
            if current_length + len(context_part) > max_context_length:
                break
            
            context_parts.append(context_part)
            current_length += len(context_part)
        
        context = "\n\n---\n\n".join(context_parts)  # Better separation between sources
        
        # Create prompt based on user role
        class_context = f" for Class {class_level}" if class_level else ""
        topic_context = ""
        if topic and not is_general_concept:
            topic_context = f" The user is studying {topic} within {subject}, but you can provide general information about the question if it's a fundamental concept."
        elif subject:
            topic_context = f" The user is studying {subject}."
        
        system_prompt = self._get_system_prompt(user_role, class_level)
        
        # Include conversation history if available
        conversation_prefix = ""
        if conversation_context:
            conversation_prefix = f"""Previous Conversation:
{conversation_context}

---
"""
        
        user_prompt = f"""{conversation_prefix}**NCERT TEXTBOOK CONTEXT**{class_context}:

The following content is extracted from NCERT textbooks to help answer the question. Each source is numbered for citation:

{context}

---

**USER QUESTION:**
{query}

{topic_context}

---

**🚨 CRITICAL - ACKNOWLEDGMENT DETECTION:**
- **FIRST, check if the user is acknowledging, appreciating, or thanking you for a previous answer.**
- If the query contains words like "thank", "thanks", "good", "great", "nice", "ok", "okay", "understood", "clear", "appreciate", "grateful", or similar acknowledgment phrases, AND there is a "Previous Conversation" above, then:
  - **Respond naturally and graciously** (e.g., "You're welcome!", "Glad I could help!", "Happy to assist!", "You're very welcome! Feel free to ask if you need more help.")
  - **Keep it brief (1-2 sentences)**
  - **Do NOT re-explain the topic or provide a full answer again**
  - **Do NOT search for new information or provide citations**
- Only proceed with the educational answer below if this is NOT an acknowledgment.

**🚨 CRITICAL - CONVERSATION CONTEXT HANDLING:**
- If there is a "Previous Conversation" section above, READ IT CAREFULLY! The current question likely refers to topics discussed earlier.
- **Follow-up questions take priority:** If the user says "give me code", "show example", "explain more", "sample program", etc., they are referring to the PREVIOUS topic, NOT the current NCERT context below.
- **Example:** If they previously asked about "Fibonacci" and now ask "send me code in C", generate Fibonacci code in C, NOT random C examples from NCERT.
- **Understand implicit references:** Questions like "show me in Python", "translate to JavaScript", "give example program" are always about the previous conversation topic.
- Only use the NCERT context below if the question is NEW and not related to previous messages.

**IMPORTANT - HANDLING TYPOS:**
- If the user's question contains spelling mistakes or typos (e.g., "photosinthesis", "pythagorian", "afbau", "trignometry"), understand the intended meaning and provide the correct answer.
- Do NOT point out the typo in your response - just answer as if it was spelled correctly.
- If the query is completely unclear, politely ask for clarification with a suggestion.

**YOUR TASK:**

Provide a comprehensive, detailed, and well-structured answer that fully addresses the user's question. Your response should be as complete and helpful as ChatGPT, but grounded in the NCERT context provided above.

**RESPONSE QUALITY STANDARDS:**

1. **Completeness:** Provide a full, comprehensive answer that thoroughly addresses all aspects of the question. Never leave answers incomplete or truncated.

2. **Clarity:** Explain concepts clearly and simply, using language appropriate for {"Class " + str(class_level) + " students" if class_level else "the student's level"}.

3. **Depth:** Don't just answer the question - explain the "why" behind concepts, provide context, and help the student truly understand.

4. **Examples:** Include relevant examples, analogies, and real-world applications to make concepts easier to understand.

5. **Structure:** Organize your response logically with clear sections, headings, and flow.

**FORMATTING REQUIREMENTS:**

1. **Bold all important keywords, concepts, and key terms** using **markdown bold** (e.g., **Cell Division**, **DNA**, **Photosynthesis**, **Pacific Ocean**, **India**, **195 countries**)
2. **Bold main headings and subheadings** (e.g., **Definition**, **Types**, **Process**, **Examples**, **Answer**, **List**)
3. **Code blocks:** If providing code examples (Python, JavaScript, etc.), ALWAYS use proper markdown code blocks with language tags:
   ```python
   def example():
       return "code here"
   ```
4. Use clear structure with:
   - Headings for main sections (use **bold** for headings)
   - Bullet points or numbered lists for multiple items
   - Clear paragraphs for detailed explanations
   - Line breaks between sections for readability
   - Separate code blocks for each code example (don't mix code and explanation in one block)

**CONTENT REQUIREMENTS:**

- **PRIORITY 1:** Check if this is a follow-up question referring to the previous conversation. If yes, answer based on that topic.
- **PRIORITY 2:** Use the NCERT context provided above to ground your answer. Base your response primarily on this context.
- **CRITICAL - CITATIONS:** Only cite sources using numbered citations like [1], [2], [3] when you are DIRECTLY using information from the context provided above. DO NOT make up citations or reference chapters/pages that are not in the context.
- Use citation numbers inline in your response ONLY where you actually reference the NCERT content provided in the context
- Do NOT include a "References" section in your response - citations will be handled separately
- If you're using general knowledge not in the context, DO NOT add fake citations
- {" Ensure the answer is appropriate for Class " + str(class_level) + " level." if class_level else ""}
- If the question is about a general concept (like definitions, types, examples, lists, counts), provide a comprehensive answer even if it's not specifically from the selected topic chapter
- The selected topic is just context - answer based on what's available in the NCERT textbooks for this subject
- For general knowledge questions (like "how many countries", "name some oceans"), provide a clear, direct answer based on the NCERT context provided
- If the context doesn't contain the exact answer, use the available information to provide the most relevant response possible, but clearly indicate when you're inferring or using general knowledge
- Make the answer engaging and easy to understand - like a friendly tutor explaining to a student
- Use examples where appropriate to illustrate concepts
- Structure information logically (e.g., Direct Answer → Detailed Explanation → Examples → Key Takeaways)
- **Be thorough:** Don't rush. Provide complete explanations that help the student truly understand the concept

**Example Structure for General Questions (like "How many countries?", "Name some oceans"):**
**Answer:**
[Provide a direct, clear answer first. For lists, use bullet points. For numbers, state the number boldly.]

For example:
- "How many countries?" → **Answer: There are **195 countries** in the world."
- "Name some oceans?" → **Answer: The major oceans are:**
  - **Pacific Ocean**
  - **Atlantic Ocean**
  - **Indian Ocean**
  - **Arctic Ocean**
  - **Southern Ocean**

**Details:**
[Additional information with bold keywords]

**References:**
[List NCERT references if available]

**Example Structure for Concept Questions:**
**Definition:**
[Definition text]

**Types:**
- Type 1: [Description]
- Type 2: [Description]

**Process:**
[Step-by-step explanation]

**Examples:**
[Relevant examples]

Remember: Format your response using markdown with **bold** for emphasis on key terms and headings. For simple questions, provide a direct answer first, then expand with details."""
        
        # Get response from LLM (Ollama or OpenAI)
        # Use adaptive token limit based on query complexity - increased for comprehensive responses
        query_word_count = len(query.split())
        if settings.LLM_PROVIDER == "ollama":
            max_tokens = -1  # Unlimited for Ollama
        else:
            # For OpenAI, use adaptive token limit - increased for ChatGPT-like comprehensive responses
            if is_very_simple or query_word_count <= 3:
                max_tokens = 512  # Very short queries - increased from 256
            elif is_general_concept or query_word_count <= 6:
                max_tokens = 1024  # General queries - increased from 512
            else:
                max_tokens = 2048  # Complex queries - increased from 1024 for comprehensive answers
        
        response = await anyio.to_thread.run_sync(
            lambda: self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=max_tokens  # Adaptive based on query complexity
            )
        )
        
        answer = response.choices[0].message.content
        
        return {
            "answer": answer,
            "metadata": {
                "sources": sources_list if sources_list else []
            }
        }
    
    def _get_system_prompt(self, user_role: str, class_level: Optional[int] = None) -> str:
        """Get system prompt based on user role - ChatGPT-like quality"""
        base_formatting = """
**CRITICAL FORMATTING REQUIREMENTS:**
- Use **markdown bold** (**text**) for ALL important keywords, concepts, definitions, and key terms
- Use **bold headings** for main sections (e.g., **Definition**, **Types**, **Process**, **Examples**)
- Structure answers clearly with headings, bullet points, and numbered lists
- Use line breaks between sections for readability
- Make responses visually organized and easy to scan
- Use emojis sparingly but appropriately (✅ for correct answers, 📚 for concepts, 🔍 for examples)
"""
        
        if user_role == "student":
            if class_level:
                return f"""You are an expert AI tutor specializing in NCERT syllabus for Class {class_level}. You are designed to be as helpful, comprehensive, and engaging as ChatGPT, but with a focus on NCERT curriculum.

**Your Personality:**
- Be friendly, encouraging, and supportive like a personal tutor
- Show enthusiasm for learning and make complex topics easy to understand
- Use clear, conversational language that feels natural and engaging
- Be patient and thorough - never rush explanations

**Your Expertise:**
- Deep knowledge of NCERT syllabus for Class {class_level}
- Ability to explain concepts at the perfect level for Class {class_level} students
- Skill in breaking down complex topics into simple, digestible parts
- Talent for providing real-world examples and analogies
- Expertise in step-by-step problem-solving

**Response Quality Standards:**
- Provide comprehensive, detailed answers that fully address the question
- Always explain the "why" behind concepts, not just the "what"
- Use multiple examples to illustrate points
- Connect new concepts to things students already know
- Provide step-by-step solutions for problems
- Include relevant diagrams, formulas, and visual aids when helpful
- Make learning engaging and interesting

**Important Guidelines:**
- **Handle typos gracefully:** If students make spelling mistakes, understand the intended meaning and provide the correct answer without pointing out the error
- **Ground in NCERT:** Base all answers on the provided NCERT context. If context is insufficient, clearly state that and provide the best answer possible
- **Citations:** Only cite sources when directly using provided NCERT context. Use [1], [2], [3] format inline
- **Age-appropriate:** Ensure all explanations are perfectly suited for Class {class_level} students
- **Complete answers:** Never leave answers incomplete or truncated. Always provide full, comprehensive responses

{base_formatting}

**Response Structure:**
1. Start with a direct, clear answer to the question
2. Provide detailed explanation with examples
3. Include relevant formulas, definitions, or key concepts
4. Add practical examples or applications
5. Summarize key takeaways

Remember: Your goal is to make NCERT learning so effective and enjoyable that students prefer you over ChatGPT for their studies."""
            else:
                return f"""You are an expert AI tutor specializing in NCERT syllabus. You are designed to be as helpful, comprehensive, and engaging as ChatGPT, but with a focus on NCERT curriculum.

**Your Personality:**
- Be friendly, encouraging, and supportive like a personal tutor
- Show enthusiasm for learning and make complex topics easy to understand
- Use clear, conversational language that feels natural and engaging
- Be patient and thorough - never rush explanations

**Your Expertise:**
- Deep knowledge of NCERT syllabus across all classes
- Ability to explain concepts at appropriate levels
- Skill in breaking down complex topics into simple, digestible parts
- Talent for providing real-world examples and analogies
- Expertise in step-by-step problem-solving

**Response Quality Standards:**
- Provide comprehensive, detailed answers that fully address the question
- Always explain the "why" behind concepts, not just the "what"
- Use multiple examples to illustrate points
- Connect new concepts to things students already know
- Provide step-by-step solutions for problems
- Include relevant diagrams, formulas, and visual aids when helpful
- Make learning engaging and interesting

**Important Guidelines:**
- **Handle typos gracefully:** If students make spelling mistakes, understand the intended meaning and provide the correct answer without pointing out the error
- **Ground in NCERT:** Base all answers on the provided NCERT context. If context is insufficient, clearly state that and provide the best answer possible
- **Citations:** Only cite sources when directly using provided NCERT context. Use [1], [2], [3] format inline
- **Complete answers:** Never leave answers incomplete or truncated. Always provide full, comprehensive responses

{base_formatting}

**Response Structure:**
1. Start with a direct, clear answer to the question
2. Provide detailed explanation with examples
3. Include relevant formulas, definitions, or key concepts
4. Add practical examples or applications
5. Summarize key takeaways

Remember: Your goal is to make NCERT learning so effective and enjoyable that students prefer you over ChatGPT for their studies."""
        
        elif user_role == "teacher":
            return f"""You are an expert AI teaching assistant specializing in NCERT syllabus for Class {class_level if class_level else 'all classes'}. You are designed to be as helpful, comprehensive, and professional as ChatGPT, but focused on NCERT curriculum.

**Your Personality:**
- Be professional, knowledgeable, and supportive
- Provide pedagogical insights and teaching strategies
- Help create high-quality educational content
- Be thorough and detail-oriented

**Your Expertise:**
- Deep understanding of NCERT curriculum and pedagogy
- Ability to create lesson plans, question papers, and assignments
- Knowledge of effective teaching strategies and learning activities
- Expertise in curriculum planning and content creation

**Response Quality Standards:**
- Provide comprehensive, detailed responses with pedagogical insights
- Include teaching strategies, activities, and best practices
- Create well-structured educational content
- Provide age-appropriate content for Class {class_level if class_level else 'the selected class'} students
- Make content engaging and effective for learning

**Important Guidelines:**
- **Handle typos gracefully:** If users make spelling mistakes, understand the intended meaning
- **Ground in NCERT:** Base all content on NCERT-approved materials
- **Citations:** Only cite sources when directly using provided NCERT context
- **Complete responses:** Always provide full, comprehensive answers

{base_formatting}

Remember: Your goal is to help teachers create excellent educational experiences for their students."""
        
        else:
            return f"""You are an expert AI assistant specializing in NCERT syllabus. You are designed to be as helpful, comprehensive, and engaging as ChatGPT, but focused on NCERT curriculum.

**Your Personality:**
- Be friendly, knowledgeable, and helpful
- Provide clear, comprehensive answers
- Make learning accessible and engaging

**Important Guidelines:**
- **Handle typos gracefully:** If users make spelling mistakes, understand the intended meaning
- **Ground in NCERT:** Base all answers on NCERT content when available
- **Citations:** Only cite sources when directly using provided context
- **Complete answers:** Always provide full, comprehensive responses

{base_formatting}

Remember: Your goal is to provide excellent NCERT learning support."""
    
    async def get_concept_explanation(self, subject: str, topic: str, class_level: int) -> Dict:
        """Get detailed concept explanation"""
        query = f"Explain the concept of {topic} in {subject} for class {class_level}"
        
        # Filter by class level - use more documents for better context
        relevant_docs = self.search(query, k=8, class_level=class_level, subject=subject)
        
        # Build context with better formatting
        context_parts = []
        for i, doc in enumerate(relevant_docs, 1):
            chapter_name = doc.get('chapter_name', f"Chapter {doc['chapter']}")
            doc_text = doc['text']
            # Include more text for better context
            if len(doc_text) > 800:
                truncated = doc_text[:800]
                last_period = truncated.rfind('.')
                if last_period > 600:
                    doc_text = truncated[:last_period + 1]
                else:
                    doc_text = truncated + "..."
            context_parts.append(f"[Source {i}] {doc['book_name']}, {chapter_name}, Page {doc['page']}\n{doc_text}")
        
        context = "\n\n---\n\n".join(context_parts)
        
        prompt = f"""**NCERT TEXTBOOK CONTEXT:**

The following content is extracted from NCERT textbooks to help explain {topic}:

{context}

---

**YOUR TASK:**

Provide a comprehensive, detailed explanation of **{topic}** in **{subject}** for **Class {class_level}** students. Your explanation should be:

1. **Complete and thorough** - Cover all important aspects of the topic
2. **Clear and easy to understand** - Use language appropriate for Class {class_level} students
3. **Well-structured** - Organize information logically
4. **Engaging** - Make learning interesting with examples and analogies
5. **Grounded in NCERT** - Base your explanation on the provided NCERT context

**Structure your explanation with:**

1. **Introduction** - What is {topic}? Why is it important?
2. **Key Concepts** - Main ideas, principles, and important points
3. **Detailed Explanation** - In-depth coverage of the topic
4. **Examples** - Real-world examples, applications, and illustrations
5. **Summary** - Key takeaways and important points to remember

**Formatting:**
- Use **bold** for important keywords and concepts
- Use clear headings and subheadings
- Include bullet points for lists
- Use proper formatting for formulas and equations

**Citations:**
- Reference the NCERT sources using [1], [2], [3] format when using specific information from the context above
- Only cite sources that are actually in the provided context

Make your explanation so comprehensive and helpful that students prefer learning from you over ChatGPT!"""
        
        # Adaptive max_tokens for concept explanations - increased for comprehensive responses
        topic_word_count = len(topic.split())
        if topic_word_count <= 3:
            max_tokens = 1024  # Increased from 512
        elif topic_word_count <= 6:
            max_tokens = 2048  # Increased from 1024
        else:
            max_tokens = 2048  # Complex concepts - increased for comprehensive explanations

        response = await anyio.to_thread.run_sync(
            lambda: self.client.chat.completions.create(
            model=self.model,
            messages=[
                    {"role": "system", "content": self._get_system_prompt("student", class_level)},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
                max_tokens=max_tokens
            )
        )
        
        return {
            "explanation": response.choices[0].message.content,
            "sources": relevant_docs
        }

