from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from typing import Optional
from pydantic import BaseModel
from datetime import datetime

from db.session import get_db
from db.models import ChatSession, ChatMessage
# Lazy import RAGEngine - only load when actually needed (in send_message)
# This prevents blocking server startup with FAISS index loading
from core.logging_config import get_logger
from core.exceptions import DatabaseError, LLMError, ValidationError
from core.validators import validate_message_content, validate_session_id, sanitize_string

logger = get_logger(__name__)

router = APIRouter()


class CreateSessionRequest(BaseModel):
    title: Optional[str] = "New Chat"


class SendMessageRequest(BaseModel):
    message: str
    regenerate_user_message_id: Optional[int] = None
    replace_assistant_message_id: Optional[int] = None


class UpdateSessionRequest(BaseModel):
    title: Optional[str] = None


@router.post("/session")
async def create_chat_session(
    session_data: CreateSessionRequest = Body(default=CreateSessionRequest()),
    db: Session = Depends(get_db)
):
    """Create a new chat session (public, no authentication required)"""
    title = (session_data.title or "New Chat").strip()
    if not title:
        title = "New Chat"
    
    from datetime import datetime
    from sqlalchemy.orm import noload
    import time
    
    start_time = time.time()
    
    session = ChatSession(
        user_id=None,
        title=title,
        updated_at=datetime.utcnow()  # Explicitly set updated_at to ensure it's not NULL
    )
    
    try:
        db.add(session)
        db.commit()
        db.refresh(session)
        
        # Return session without loading relationships for faster response
        result = db.query(ChatSession).options(
            noload(ChatSession.messages),
            noload(ChatSession.user)
        ).filter(ChatSession.id == session.id).first()
        
        elapsed = time.time() - start_time
        if elapsed > 0.5:  # Log slow queries
            logger.warning(f"Slow query: create_chat_session took {elapsed:.2f}s")
        
        return result
    except Exception as e:
        db.rollback()
        error_msg = str(e)
        logger.error(f"Error creating chat session: {error_msg}", exc_info=True)
        if "connection" in error_msg.lower() or "timeout" in error_msg.lower():
            raise DatabaseError("Database connection error. Please try again in a moment.")
        raise HTTPException(
            status_code=500,
            detail=f"Error creating chat session: {error_msg}"
        )


@router.get("/sessions")
async def get_chat_sessions(
    db: Session = Depends(get_db)
):
    """Get all chat sessions (public, no authentication required)"""
    try:
        from sqlalchemy.orm import noload
        from sqlalchemy import desc
        import time
        
        start_time = time.time()
        
        # Optimize query: only select needed columns, limit results, and don't load relationships
        # Using noload to prevent loading messages relationship which can be very slow
        sessions = db.query(ChatSession).options(
            noload(ChatSession.messages),  # Don't load messages - we don't need them for the list
            noload(ChatSession.user)  # Don't load user - we don't need it for public sessions
        ).filter(
            ChatSession.user_id.is_(None)
        ).order_by(
            desc(ChatSession.updated_at),
            desc(ChatSession.created_at)  # Fallback to created_at if updated_at is NULL
        ).limit(50).all()
        
        elapsed = time.time() - start_time
        if elapsed > 1.0:  # Log slow queries
            logger.warning(f"Slow query: get_chat_sessions took {elapsed:.2f}s")
        
        return sessions or []
    except Exception as e:
        error_msg = str(e)
        logger.error(f"Error fetching chat sessions: {error_msg}", exc_info=True)
        if "connection" in error_msg.lower() or "timeout" in error_msg.lower():
            raise DatabaseError("Database connection error. Please try again in a moment.")
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching chat sessions: {error_msg}"
        )


@router.get("/session/{session_id}/messages")
async def get_chat_messages(
    session_id: int,
    db: Session = Depends(get_db)
):
    """Get messages for a chat session (public, no authentication required)"""
    try:
        # Optimize: Check session exists first (faster than loading all messages)
        session = db.query(ChatSession.id).filter(
            ChatSession.id == session_id
        ).first()
        
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")
        
        # Optimize: Use index on session_id, limit to reasonable number
        messages = db.query(ChatMessage).filter(
            ChatMessage.session_id == session_id
        ).order_by(ChatMessage.created_at.asc()).limit(1000).all()
        
        return messages or []
    except HTTPException:
        # Re-raise HTTPExceptions as-is (they're handled by FastAPI)
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching messages: {str(e)}"
        )


@router.post("/session/{session_id}/message")
async def send_message(
    session_id: int,
    message_data: SendMessageRequest = Body(...),
    db: Session = Depends(get_db)
):
    """Send a message in a chat session (public, no authentication required)"""
    # Validate session ID
    if not validate_session_id(session_id):
        raise ValidationError("Invalid session ID")
    
    # Validate and sanitize message
    is_valid, error_msg = validate_message_content(message_data.message)
    if not is_valid:
        raise ValidationError(error_msg or "Invalid message content")
    
    message_text = sanitize_string(message_data.message.strip())
    regenerate_user_message_id = message_data.regenerate_user_message_id
    replace_assistant_message_id = message_data.replace_assistant_message_id

    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")

    # --------------------------
    # Handle user message
    # --------------------------
    if regenerate_user_message_id:
        existing_user_message = db.query(ChatMessage).filter(
            ChatMessage.id == regenerate_user_message_id,
            ChatMessage.session_id == session_id,
            ChatMessage.role == "user"
        ).first()

        if not existing_user_message:
            raise HTTPException(status_code=404, detail="Original message not found for regeneration")

        user_message = existing_user_message
        message_text = existing_user_message.content

    else:
        # Validation already done above, but double-check
        if not message_text:
            raise ValidationError("Message cannot be empty")

        try:
            user_message = ChatMessage(
                session_id=session_id,
                role="user",
                content=message_text
            )
            db.add(user_message)
            db.commit()
            db.refresh(user_message)
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Error saving message: {str(e)}"
            )

    # Count user messages for auto-title
    existing_user_messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id,
        ChatMessage.role == "user"
    ).count()
    is_first_message = existing_user_messages == 1

    # --------------------------
    # Get AI response using RAG
    # --------------------------
    try:
        # Lazy import to avoid blocking server startup
        from services.rag_engine import RAGEngine
        rag_engine = RAGEngine()

        response = await rag_engine.get_response(
            query=message_text,
            user_role="student",
            session_id=session_id,
            class_level=None,
            subject=None,
            topic=None
        )
        
        if not response or "answer" not in response:
            raise HTTPException(
                status_code=500,
                detail="Failed to get AI response. Please try again."
            )
        
        answer = response["answer"]
        metadata = response.get("metadata", {})
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        error_message = str(e)
        logger.error(f"Error generating AI response: {error_message}", exc_info=True)
        
        # Provide user-friendly error messages
        if "Ollama" in error_message or "ollama" in error_message.lower():
            if "not running" in error_message.lower() or "cannot connect" in error_message.lower():
                detail = "Ollama server is not running. Please start it with: ollama serve"
            elif "timeout" in error_message.lower():
                detail = f"Request timed out. Ollama is taking too long to respond. Please try again."
            else:
                detail = f"Ollama connection error. Please check if Ollama is running."
        else:
            detail = f"Error generating response. Please try again."
        
        raise LLMError(detail)
    
    # --------------------------
    # Auto-generate chat title
    # --------------------------
    if is_first_message and (session.title == "New Chat" or not session.title):
        try:
            title_prompt = (
                f"Generate a concise title (max 6 words) for a conversation that starts with: "
                f"\"{message_text}\"\n"
                "Return only the title."
            )
            
            title_response = rag_engine.client.chat.completions.create(
                model=rag_engine.model,
                messages=[
                    {"role": "system", "content": "You generate concise titles for conversations."},
                    {"role": "user", "content": title_prompt}
                ],
                temperature=0.7,
                max_tokens=20
            )
            
            generated_title = title_response.choices[0].message.content.strip().strip('"\'')
            if generated_title and len(generated_title) <= 60:
                session.title = generated_title
            else:
                words = message_text.split()[:5]
                session.title = " ".join(words) if words else "New Chat"

        except Exception:
            words = message_text.split()[:5]
            session.title = " ".join(words) if words else "New Chat"
    
    # --------------------------
    # Save assistant message
    # --------------------------
    try:
        if replace_assistant_message_id:
            # Delete the old assistant message first
            old_assistant_message = db.query(ChatMessage).filter(
                ChatMessage.id == replace_assistant_message_id,
                ChatMessage.session_id == session_id,
                ChatMessage.role == "assistant"
            ).first()

            if old_assistant_message:
                # Delete the old message
                db.delete(old_assistant_message)
            
            # Create a new assistant message with the new response
            assistant_message = ChatMessage(
                session_id=session_id,
                role="assistant",
                content=answer,
                message_metadata=metadata
            )
            db.add(assistant_message)

        else:
            assistant_message = ChatMessage(
                session_id=session_id,
                role="assistant",
                content=answer,
                message_metadata=metadata
            )
            db.add(assistant_message)

        session.updated_at = datetime.utcnow()

        db.commit()
        db.refresh(assistant_message)
        db.refresh(session)

        return {
            "user_message": user_message,
            "assistant_message": assistant_message,
            "session": session
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error saving assistant message: {str(e)}"
        )


@router.put("/session/{session_id}/message/{message_id}")
async def update_message(
    session_id: int,
    message_id: int,
    message_data: SendMessageRequest = Body(...),
    db: Session = Depends(get_db)
):
    """Update a message content (public, no authentication required)"""
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    message = db.query(ChatMessage).filter(
        ChatMessage.id == message_id,
        ChatMessage.session_id == session_id,
        ChatMessage.role == "user"
    ).first()
    
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    message_text = message_data.message.strip()
    if not message_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    if len(message_text) > 5000:
        raise HTTPException(status_code=400, detail="Message is too long (max 5000 characters)")
    
    try:
        # Delete all messages after this one (both user and assistant)
        # This allows the conversation to be "rewound" to this point
        messages_to_delete = db.query(ChatMessage).filter(
            ChatMessage.session_id == session_id,
            ChatMessage.created_at > message.created_at
        ).all()
        
        deleted_count = 0
        for msg in messages_to_delete:
            db.delete(msg)
            deleted_count += 1
        
        # Update the message content
        message.content = message_text
        db.commit()
        db.refresh(message)
        db.refresh(session)
        
        return {
            "message": message,
            "session": session,
            "deleted_messages_count": deleted_count
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error updating message: {str(e)}"
        )


@router.delete("/session/{session_id}")
async def delete_chat_session(
    session_id: int,
    db: Session = Depends(get_db)
):
    """Delete a chat session (public, no authentication required)"""
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    db.delete(session)
    db.commit()
    
    return {"message": "Chat session deleted successfully"}


@router.put("/session/{session_id}")
async def update_chat_session(
    session_id: int,
    session_data: UpdateSessionRequest = Body(...),
    db: Session = Depends(get_db)
):
    """Update chat session title (public, no authentication required)"""
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    
    try:
        if session_data.title is not None:
            title = session_data.title.strip()
            if not title:
                title = "New Chat"
            if len(title) > 100:
                title = title[:100]
            session.title = title
        
        session.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(session)
        return session

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error updating session: {str(e)}"
        )


@router.delete("/sessions/clear-all")
async def clear_all_chat_sessions(
    db: Session = Depends(get_db)
):
    """Delete all chat sessions (public, no authentication required)"""
    try:
        # Get all public sessions (where user_id is None)
        sessions = db.query(ChatSession).filter(
            ChatSession.user_id.is_(None)
        ).all()
        
        session_ids = [session.id for session in sessions]
        
        if not session_ids:
            return {
                "message": "No chat sessions to clear",
                "deleted_count": 0
            }
        
        # First, delete all messages associated with these sessions
        messages_deleted = db.query(ChatMessage).filter(
            ChatMessage.session_id.in_(session_ids)
        ).delete(synchronize_session=False)
        
        # Then delete the sessions
        sessions_deleted = db.query(ChatSession).filter(
            ChatSession.id.in_(session_ids)
        ).delete(synchronize_session=False)
        
        db.commit()
        
        return {
            "message": "All chat sessions cleared successfully",
            "deleted_count": sessions_deleted,
            "messages_deleted": messages_deleted
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error clearing chat sessions: {str(e)}"
        )
