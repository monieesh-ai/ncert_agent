"""
Input validation and sanitization utilities.
"""
import re
from typing import Optional
from pydantic import BaseModel, field_validator

from core.logging_config import get_logger

logger = get_logger(__name__)


def sanitize_string(value: str, max_length: Optional[int] = None) -> str:
    """
    Sanitize string input by removing dangerous characters and trimming.
    
    Args:
        value: Input string
        max_length: Maximum allowed length
    
    Returns:
        Sanitized string
    """
    if not isinstance(value, str):
        return ""
    
    # Remove null bytes and control characters (except newlines and tabs)
    sanitized = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F]', '', value)
    
    # Trim whitespace
    sanitized = sanitized.strip()
    
    # Limit length if specified
    if max_length and len(sanitized) > max_length:
        sanitized = sanitized[:max_length]
        logger.warning(f"String truncated to {max_length} characters")
    
    return sanitized


def validate_session_id(session_id: int) -> bool:
    """Validate session ID is positive integer"""
    return isinstance(session_id, int) and session_id > 0


def validate_message_content(content: str, max_length: int = 5000) -> tuple[bool, Optional[str]]:
    """
    Validate message content.
    
    Returns:
        (is_valid, error_message)
    """
    if not content or not isinstance(content, str):
        return False, "Message cannot be empty"
    
    if len(content.strip()) == 0:
        return False, "Message cannot be empty"
    
    if len(content) > max_length:
        return False, f"Message is too long (max {max_length} characters)"
    
    # Check for suspicious patterns (basic XSS prevention)
    dangerous_patterns = [
        r'<script[^>]*>',
        r'javascript:',
        r'on\w+\s*=',
    ]
    
    for pattern in dangerous_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            logger.warning(f"Potentially dangerous content detected: {pattern}")
            # Don't reject, but log it
    
    return True, None


def validate_class_level(class_level: Optional[int]) -> bool:
    """Validate class level is between 1 and 12"""
    if class_level is None:
        return True
    return isinstance(class_level, int) and 1 <= class_level <= 12

