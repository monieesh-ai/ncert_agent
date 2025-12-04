from typing import List, Dict, Optional

from core.config import settings
from services.rag_engine import RAGEngine

class LessonPlanner:
    def __init__(self):
        self.rag_engine = RAGEngine()
        # Use the same LLM client as RAGEngine (Ollama or OpenAI)
        self.client = self.rag_engine.client
        self.model = self.rag_engine.model
    
    async def generate_lesson_plan(
        self,
        class_level: int,
        subject: str,
        chapter: str,
        topic: str,
        duration_minutes: int,
        learning_objectives: Optional[List[str]] = None
    ) -> Dict:
        """Generate comprehensive lesson plan"""
        
        # Search for relevant NCERT content (filtered by class level AND subject)
        query = f"{subject} class {class_level} {chapter} {topic}"
        relevant_docs = self.rag_engine.search(query, k=5, class_level=class_level, subject=subject)
        
        context = "\n\n".join([
            f"[Chapter {doc['chapter']}, Page {doc['page']}]\n{doc['text']}"
            for doc in relevant_docs
        ])
        
        objectives_text = "\n".join(learning_objectives) if learning_objectives else "Create appropriate learning objectives"
        
        # JSON structure template (using regular string to avoid f-string nesting issues)
        json_structure = """{
  "title": "Lesson Title",
  "overview": "Brief overview",
  "learning_objectives": ["Objective 1", "Objective 2"],
  "introduction": {
    "duration": "5 minutes",
    "activities": ["Activity 1", "Activity 2"]
  },
  "main_teaching_activities": {
    "duration": "30 minutes",
    "activities": [
      {"time": "10 minutes", "description": "Activity description"},
      {"time": "10 minutes", "description": "Activity description"}
    ]
  },
  "student_activities": {
    "duration": "15 minutes",
    "activities": [
      {"time": "7 minutes", "description": "Activity description"},
      {"time": "8 minutes", "description": "Activity description"}
    ]
  },
  "assessment_questions": ["Question 1", "Question 2"],
  "homework_assignment": {
    "description": "Homework description",
    "due_date": "One week from the lesson"
  },
  "ncert_page_references": ["Chapter 1, Page 6", "Chapter 1, Page 272"]
}"""
        
        prompt = f"""Create a detailed LEARNING PLAN (how to learn, not how to teach) for:
Class: {class_level}
Subject: {subject}
Chapter: {chapter}
Topic: {topic}
Duration: {duration_minutes} minutes

**CRITICAL REQUIREMENTS:**
- This is a LEARNING PLAN for students to learn the topic "{topic}" from Class {class_level} {subject}
- Focus on "HOW TO LEARN" this topic easily and effectively
- Use ONLY the NCERT content provided below from Class {class_level} {subject} textbook
- DO NOT use content from other classes (e.g., Class 3, Class 5, etc.)
- DO NOT use content from other subjects
- The learning plan must be appropriate for Class {class_level} students studying {subject}
- Concepts and difficulty must match the complexity level of Class {class_level} {subject}

**LEARNING PLAN FOCUS:**
- Help students understand the topic step-by-step
- Provide easy-to-follow learning strategies
- Break down complex concepts into simple parts
- Include practice activities for students to do themselves
- Suggest resources and methods to master the topic

Learning Objectives:
{objectives_text}

NCERT Content Reference (Class {class_level} {subject} - Topic: {topic}):
{context if context else "No specific NCERT content found. Create a learning plan appropriate for Class {class_level} {subject} based on the chapter and topic specified."}

Create a learning plan with:
1. Title and overview (what students will learn about {topic})
2. Learning objectives (what students should be able to do after learning) - must be suitable for Class {class_level} level
3. Introduction (5 min) - how to get started with this topic, what to know first
4. Main learning activities (30 min) - step-by-step guide on how to learn the topic, with time and description for each step
5. Practice activities (15 min) - exercises and activities students can do to practice and reinforce learning
6. Self-assessment questions - questions for students to test their understanding
7. Additional practice/homework - exercises and problems for further practice with description and due_date
8. NCERT page references

IMPORTANT: 
- Return ONLY valid JSON format. The JSON should have this structure:
{json_structure}
- Focus on STUDENT LEARNING, not teaching methods
- Ensure all content is appropriate for Class {class_level} {subject} students
- Do NOT include activities or concepts from lower classes (e.g., basic time concepts for Class 10)
- Do NOT include content from other subjects
- Make it easy to understand and follow for students

Return ONLY the JSON object, no markdown code blocks, no additional text."""
        
        # Note: response_format is OpenAI-specific, Ollama will ignore it
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": f"You are an expert NCERT curriculum learning guide creator for Class {class_level} {subject}. Create learning plans that help students learn topics easily and effectively. Focus on 'how to learn' rather than 'how to teach'. Always create learning plans appropriate for the specified class level and subject. DO NOT use content from other classes or subjects. Always return valid JSON format."},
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
                    {"role": "system", "content": f"You are an expert NCERT curriculum learning guide creator for Class {class_level} {subject}. Create learning plans that help students learn topics easily and effectively. Focus on 'how to learn' rather than 'how to teach'. Always create learning plans appropriate for the specified class level and subject. DO NOT use content from other classes or subjects. Always return valid JSON format."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=2000
            )
        
        # Parse JSON response
        import json
        import re
        
        try:
            content = response.choices[0].message.content
            # Try to extract JSON
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                lesson_data = json.loads(json_match.group(0))
            else:
                lesson_data = json.loads(content)
            
            # Build ncert_references from relevant_docs
            ncert_refs = []
            seen_refs = set()
            for doc in relevant_docs:
                ref_key = f"{doc.get('book_name', '')}_{doc.get('chapter', '')}_{doc.get('page', '')}"
                if ref_key not in seen_refs:
                    seen_refs.add(ref_key)
                    ncert_refs.append({
                        "chapter": doc.get('chapter', ''),
                        "page": doc.get('page', ''),
                        "book": doc.get('book_name', 'NCERT Textbook')
                    })
            
            # Merge parsed data with metadata
            lesson_plan = {
                "title": lesson_data.get('title', f"{topic} - Class {class_level}"),
                "subject": subject,
                "class_level": class_level,
                "chapter": chapter,
                "topic": topic,
                "duration": duration_minutes,
                "overview": lesson_data.get('overview', ''),
                "learning_objectives": lesson_data.get('learning_objectives', learning_objectives or []),
                "introduction": lesson_data.get('introduction', {}),
                "main_teaching_activities": lesson_data.get('main_teaching_activities', {}),
                "student_activities": lesson_data.get('student_activities', {}),
                "assessment_questions": lesson_data.get('assessment_questions', []),
                "homework_assignment": lesson_data.get('homework_assignment', {}),
                "ncert_page_references": lesson_data.get('ncert_page_references', []),
                "content": content,  # Keep original for fallback
                "ncert_references": ncert_refs
            }
            
            return lesson_plan
        except Exception as e:
            # Fallback to original format if JSON parsing fails
            return {
                "title": f"{topic} - Class {class_level}",
                "subject": subject,
                "class_level": class_level,
                "chapter": chapter,
                "topic": topic,
                "duration": duration_minutes,
                "objectives": learning_objectives or [],
                "content": response.choices[0].message.content,
                "ncert_references": [
                    {
                        "chapter": doc['chapter'],
                        "page": doc['page'],
                        "book": doc['book_name']
                    }
                    for doc in relevant_docs
                ],
                "activities": [],
                "assessment": "",
                "homework": ""
            }
    
    async def generate_activity_ideas(
        self,
        class_level: int,
        subject: str,
        topic: str,
        num_activities: int = 5
    ) -> List[Dict]:
        """Generate classroom activity ideas"""
        
        prompt = f"""Generate {num_activities} engaging classroom activities for:
Class: {class_level}
Subject: {subject}
Topic: {topic}

Each activity should include:
- Activity name
- Duration
- Materials needed
- Step-by-step instructions
- Learning outcomes
- Assessment method

Make activities hands-on, interactive, and NCERT-aligned."""
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You are an innovative educator creating engaging classroom activities."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.8,
            max_tokens=1500
        )
        
        return {
            "activities": response.choices[0].message.content
        }

