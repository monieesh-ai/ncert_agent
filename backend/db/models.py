from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON, Enum as SQLEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from db.session import Base
import enum

class UserRole(str, enum.Enum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String)
    role = Column(SQLEnum(UserRole), nullable=False)
    is_active = Column(Boolean, default=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    school = relationship("School", back_populates="users")
    student_profile = relationship("StudentProfile", back_populates="user", uselist=False)
    teacher_profile = relationship("TeacherProfile", back_populates="user", uselist=False)
    chat_sessions = relationship("ChatSession", back_populates="user")

class School(Base):
    __tablename__ = "schools"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    code = Column(String, unique=True, index=True)
    address = Column(Text)
    city = Column(String)
    state = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    users = relationship("User", back_populates="school")

class StudentProfile(Base):
    __tablename__ = "student_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    class_level = Column(Integer)  # 1-12
    section = Column(String)
    roll_number = Column(String)
    
    user = relationship("User", back_populates="student_profile")
    test_attempts = relationship("TestAttempt", back_populates="student")

class TeacherProfile(Base):
    __tablename__ = "teacher_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True)
    subjects = Column(JSON)  # List of subjects taught
    classes = Column(JSON)  # List of classes taught
    employee_id = Column(String)
    
    user = relationship("User", back_populates="teacher_profile")
    generated_papers = relationship("QuestionPaper", back_populates="teacher")

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)  # Made nullable for public access, added index
    title = Column(String)
    role = Column(String, nullable=True)  # student or teacher
    class_level = Column(Integer, nullable=True)  # 1-12
    subject = Column(String, nullable=True)  # Selected subject for this chat
    topic = Column(String, nullable=True)  # Selected topic for this chat
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)  # Added index for faster ordering
    
    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), index=True)  # Added index for faster filtering
    role = Column(String)  # user, assistant, system
    content = Column(Text)
    message_metadata = Column(JSON)  # For storing citations, references
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)  # Added index for faster ordering
    
    session = relationship("ChatSession", back_populates="messages")

class QuestionPaper(Base):
    __tablename__ = "question_papers"
    
    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("teacher_profiles.id"))
    title = Column(String)
    class_level = Column(Integer)
    subject = Column(String)
    total_marks = Column(Integer)
    difficulty = Column(String)
    questions = Column(JSON)
    answer_key = Column(JSON)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    teacher = relationship("TeacherProfile", back_populates="generated_papers")

class TestAttempt(Base):
    __tablename__ = "test_attempts"
    
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("student_profiles.id"))
    test_type = Column(String)  # mock_test, practice, quiz
    subject = Column(String)
    chapter = Column(String)
    score = Column(Integer)
    total_marks = Column(Integer)
    answers = Column(JSON)
    feedback = Column(JSON)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    student = relationship("StudentProfile", back_populates="test_attempts")

class NCERTDocument(Base):
    __tablename__ = "ncert_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    class_level = Column(Integer)
    subject = Column(String)
    book_name = Column(String)
    chapter_number = Column(Integer)
    chapter_name = Column(String)
    file_path = Column(String)
    is_processed = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

