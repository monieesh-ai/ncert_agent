from typing import List, Dict, Optional
import json
import uuid
import re

from core.config import settings
from services.rag_engine import RAGEngine

class QuestionGenerator:
    def __init__(self):
        self.rag_engine = RAGEngine()
        # Use the same LLM client as RAGEngine (Ollama or OpenAI)
        self.client = self.rag_engine.client
        self.model = self.rag_engine.model
    
    def _extract_json_from_response(self, content: str) -> any:
        """Extract JSON from OpenAI response, handling markdown code blocks"""
        try:
            # First, try direct JSON parsing
            return json.loads(content)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            json_match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?```', content)
            if json_match:
                try:
                    return json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass
            
            # Try to find JSON array or object
            array_match = re.search(r'\[[\s\S]*\]', content)
            if array_match:
                try:
                    return json.loads(array_match.group(0))
                except json.JSONDecodeError:
                    pass
            
            object_match = re.search(r'\{[\s\S]*\}', content)
            if object_match:
                try:
                    return json.loads(object_match.group(0))
                except json.JSONDecodeError:
                    pass
        
        raise ValueError(f"Could not parse JSON from response: {content[:200]}...")
    
    async def generate_practice_questions(
        self,
        subject: str,
        chapter: Optional[str],
        topic: Optional[str],
        difficulty: str,
        num_questions: int,
        class_level: Optional[int] = None,
        marks: int = 2
    ) -> List[Dict]:
        """Generate practice questions"""
        
        # Search for relevant content (filtered by class level if provided)
        query = f"{subject} {chapter or ''} {topic or ''}"
        relevant_docs = self.rag_engine.search(query, k=5, class_level=class_level, subject=subject)
        
        context = "\n\n".join([doc['text'] for doc in relevant_docs])
        
        # Detect if subject is Hindi - generate questions in Hindi
        is_hindi = 'hindi' in subject.lower()
        language_instruction = ""
        if is_hindi:
            class_text = f"Class {class_level}" if class_level else "primary"
            language_instruction = f"\n- Generate ALL questions and options in HINDI (Devanagari script)\n- Use simple Hindi suitable for {class_text} students\n- Questions should be about stories, poems, comprehension, and basic grammar from Hindi textbook"
        
        prompt = f"""Based on the following NCERT content, generate EXACTLY {num_questions} MULTIPLE CHOICE QUESTIONS (MCQ) only.{language_instruction}

NCERT Content:
{context}

Requirements:
- Difficulty: {difficulty}
- Subject: {subject}
- Chapter: {chapter or 'Any'}
- Topic: {topic or 'Any'}
- ALL questions MUST be Multiple Choice Questions (MCQ) with exactly 4 options
- Each question must have exactly 4 options: A, B, C, D
- Each question is worth {marks} mark{'s' if marks > 1 else ''}
- Include NCERT chapter and page references
- Provide clear explanations for each answer

IMPORTANT: Return a valid JSON object with a "questions" array. ALL questions must follow this MCQ format:

{{
  "questions": [
    {{
      "question_text": "Full question text here",
      "question_type": "mcq",
      "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
      "correct_answer": "Option A text",
      "correct_answer_index": 0,
      "explanation": "Detailed explanation of why this answer is correct",
      "marks": {marks},
      "ncert_reference": {{"chapter": "Chapter name", "page": "Page number"}}
    }},
    {{
      "question_text": "Another multiple choice question",
      "question_type": "mcq",
      "options": ["Option A text", "Option B text", "Option C text", "Option D text"],
      "correct_answer": "Option B text",
      "correct_answer_index": 1,
      "explanation": "Detailed explanation of why this answer is correct",
      "marks": {marks},
      "ncert_reference": {{"chapter": "Chapter name", "page": "Page number"}}
    }}
  ]
}}

CRITICAL: 
- ALL {num_questions} questions MUST be MCQ format
- Each question MUST have exactly 4 options
- Each question MUST have "marks": {marks}
- Do NOT include short answer or long answer questions
- Return ONLY valid JSON, no markdown."""
        
        # Prepare system message based on subject language
        system_message = "You are an expert NCERT question paper creator specializing in Multiple Choice Questions (MCQ). You MUST generate ONLY MCQ questions with exactly 4 options each. Always return valid JSON object with a 'questions' array."
        if is_hindi:
            system_message += " For Hindi subject, generate ALL questions and options in Hindi (Devanagari script) based on Hindi textbook stories, poems, and comprehension."
        
        # Note: response_format is OpenAI-specific, Ollama will ignore it
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=2000,
                response_format={"type": "json_object"} if settings.LLM_PROVIDER == "openai" else None
            )
        except TypeError:
            # Ollama doesn't support response_format, so retry without it
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=2000
            )
        
        try:
            content = response.choices[0].message.content
            result = self._extract_json_from_response(content)
            
            # Extract questions array from object
            if isinstance(result, dict) and 'questions' in result:
                questions = result['questions']
            elif isinstance(result, list):
                questions = result
            else:
                questions = [result]
            
            # Validate and normalize MCQ format
            validated_questions = []
            for q in questions:
                # Ensure question_type is mcq
                if q.get('question_type') != 'mcq':
                    q['question_type'] = 'mcq'
                
                # Ensure options exist and have exactly 4 options
                if not q.get('options') or not isinstance(q.get('options'), list):
                    # Skip questions without proper options
                    continue
                
                if len(q['options']) != 4:
                    # If not exactly 4, pad or truncate
                    while len(q['options']) < 4:
                        q['options'].append(f"Option {chr(65 + len(q['options']))}")
                    q['options'] = q['options'][:4]
                
                # Calculate correct_answer_index if not provided
                if 'correct_answer_index' not in q or q['correct_answer_index'] is None:
                    correct_answer = q.get('correct_answer', '')
                    # Try to find index by matching text
                    for idx, opt in enumerate(q['options']):
                        if correct_answer == opt or correct_answer.lower() == opt.lower():
                            q['correct_answer_index'] = idx
                            break
                    # If not found, try to match by letter (A, B, C, D)
                    if 'correct_answer_index' not in q or q['correct_answer_index'] is None:
                        answer_upper = correct_answer.upper()
                        if 'A' in answer_upper:
                            q['correct_answer_index'] = 0
                        elif 'B' in answer_upper:
                            q['correct_answer_index'] = 1
                        elif 'C' in answer_upper:
                            q['correct_answer_index'] = 2
                        elif 'D' in answer_upper:
                            q['correct_answer_index'] = 3
                        else:
                            # Default to first option
                            q['correct_answer_index'] = 0
                
                # Ensure correct_answer matches the option
                if q['correct_answer_index'] < len(q['options']):
                    q['correct_answer'] = q['options'][q['correct_answer_index']]
                
                # Add unique ID
                q['id'] = str(uuid.uuid4())
                
                # Ensure marks is set (use provided marks parameter)
                if 'marks' not in q or q['marks'] != marks:
                    q['marks'] = marks
                
                validated_questions.append(q)
            
            return validated_questions
        except Exception as e:
            # Log the error for debugging
            print(f"⚠️ Question generation parsing error: {str(e)}")
            print(f"Response content: {response.choices[0].message.content[:300]}...")
            return []
    
    async def generate_question_paper(
        self,
        class_level: int,
        subject: str,
        total_marks: int,
        difficulty_distribution: Dict[str, int],
        chapters: List[str],
        num_variants: int,
        include_answer_key: bool
    ) -> Dict:
        """Generate complete question paper"""
        
        papers = []
        
        for variant in range(num_variants):
            questions = []
            current_marks = 0
            
            # Generate questions for each difficulty level
            for difficulty, percentage in difficulty_distribution.items():
                # percentage is already a decimal (e.g., 0.4 for 40%), not a percentage value
                marks_needed = int(percentage * total_marks)
                
                # Generate questions (filtered by class_level)
                qs = await self.generate_practice_questions(
                    subject=subject,
                    chapter=None,  # Will pull from all chapters
                    topic=None,
                    difficulty=difficulty,
                    num_questions=marks_needed // 2,  # Approximate
                    class_level=class_level
                )
                
                questions.extend(qs)
                current_marks += sum(q['marks'] for q in qs)
            
            paper = {
                "variant": chr(65 + variant),  # A, B, C...
                "title": f"Class {class_level} {subject} - Question Paper {chr(65 + variant)}",
                "class_level": class_level,
                "subject": subject,
                "total_marks": total_marks,
                "questions": questions
            }
            
            if include_answer_key:
                paper["answer_key"] = {
                    q['id']: {
                        "answer": q['correct_answer'],
                        "explanation": q.get('explanation', ''),
                        "marks": q['marks']
                    }
                    for q in questions
                }
            
            papers.append(paper)
        
        return papers[0] if num_variants == 1 else {"papers": papers}
    
    async def generate_assignment(
        self,
        class_level: int,
        subject: str,
        chapter: str,
        difficulty: str,
        num_questions: int,
        include_solutions: bool
    ) -> Dict:
        """Generate assignment"""
        
        mcq_count = max(1, num_questions // 2)
        open_ended_count = max(0, num_questions - mcq_count)

        questions: List[Dict] = []

        if mcq_count > 0:
            questions.extend(
                await self.generate_practice_questions(
                    subject=subject,
                    chapter=chapter,
                    topic=None,
                    difficulty=difficulty,
                    num_questions=mcq_count,
                    class_level=class_level
                )
            )

        if open_ended_count > 0:
            open_ended = await self.generate_practice_questions(
                subject=subject,
                chapter=chapter,
                topic=None,
                difficulty=difficulty,
                num_questions=open_ended_count,
                class_level=class_level
            )

            for question in open_ended:
                question['question_type'] = 'short_answer'
                question.pop('options', None)
                question.pop('correct_answer_index', None)
            questions.extend(open_ended)
        
        assignment = {
            "title": f"Assignment: {subject} - {chapter}",
            "class_level": class_level,
            "subject": subject,
            "chapter": chapter,
            "questions": questions
        }
        
        if include_solutions:
            assignment["solutions"] = {
                q['id']: {
                    "answer": q['correct_answer'],
                    "explanation": q.get('explanation', '')
                }
                for q in questions
            }
        
        return assignment
    
