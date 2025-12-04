"""
Custom middleware for the application.
"""
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
from typing import Dict, Tuple
import time
from collections import defaultdict
from datetime import datetime, timedelta

from core.logging_config import get_logger
from core.config import settings
from core.exceptions import RateLimitError

logger = get_logger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware.
    Simple in-memory rate limiter (use Redis for production with multiple workers).
    """
    
    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.rate_limits: Dict[str, list] = defaultdict(list)
        self.cleanup_interval = 300  # Clean up old entries every 5 minutes
        self.last_cleanup = datetime.now()
    
    def get_client_ip(self, request: Request) -> str:
        """Get client IP address"""
        # Check for forwarded IP (when behind proxy)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"
    
    def is_rate_limited(self, ip: str, limit_per_minute: int, limit_per_hour: int) -> Tuple[bool, str]:
        """
        Check if IP is rate limited.
        
        Returns:
            (is_limited, message)
        """
        now = datetime.now()
        
        # Cleanup old entries periodically
        if (now - self.last_cleanup).seconds > self.cleanup_interval:
            self._cleanup_old_entries(now)
            self.last_cleanup = now
        
        # Get request timestamps for this IP
        timestamps = self.rate_limits[ip]
        
        # Remove timestamps older than 1 hour
        one_hour_ago = now - timedelta(hours=1)
        timestamps[:] = [ts for ts in timestamps if ts > one_hour_ago]
        
        # Check per-minute limit
        one_minute_ago = now - timedelta(minutes=1)
        recent_requests = [ts for ts in timestamps if ts > one_minute_ago]
        
        if len(recent_requests) >= limit_per_minute:
            return True, f"Rate limit exceeded: {limit_per_minute} requests per minute"
        
        # Check per-hour limit
        if len(timestamps) >= limit_per_hour:
            return True, f"Rate limit exceeded: {limit_per_hour} requests per hour"
        
        # Add current request
        timestamps.append(now)
        
        return False, ""
    
    def _cleanup_old_entries(self, now: datetime):
        """Remove old entries from rate limit tracking"""
        one_hour_ago = now - timedelta(hours=1)
        ips_to_remove = []
        
        for ip, timestamps in self.rate_limits.items():
            timestamps[:] = [ts for ts in timestamps if ts > one_hour_ago]
            if not timestamps:
                ips_to_remove.append(ip)
        
        for ip in ips_to_remove:
            del self.rate_limits[ip]
    
    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health checks
        if request.url.path in ["/health", "/", "/docs", "/openapi.json", "/redoc"]:
            return await call_next(request)
        
        # Skip rate limiting if disabled
        if not settings.RATE_LIMIT_ENABLED:
            return await call_next(request)
        
        # Get client IP
        client_ip = self.get_client_ip(request)
        
        # Check rate limit
        is_limited, message = self.is_rate_limited(
            client_ip,
            settings.RATE_LIMIT_PER_MINUTE,
            settings.RATE_LIMIT_PER_HOUR
        )
        
        if is_limited:
            logger.warning(
                f"Rate limit exceeded for IP: {client_ip}",
                extra={"path": request.url.path, "ip": client_ip}
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": True,
                    "message": message,
                    "type": "RateLimitError"
                },
                headers={"Retry-After": "60"}
            )
        
        response = await call_next(request)
        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for request/response logging"""
    
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # Log request
        logger.info(
            f"{request.method} {request.url.path}",
            extra={
                "method": request.method,
                "path": request.url.path,
                "client_ip": request.client.host if request.client else "unknown"
            }
        )
        
        try:
            response = await call_next(request)
            process_time = time.time() - start_time
            
            # Log response
            logger.info(
                f"{request.method} {request.url.path} - {response.status_code} - {process_time:.3f}s",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "process_time": process_time
                }
            )
            
            # Add process time header
            response.headers["X-Process-Time"] = str(process_time)
            return response
            
        except Exception as e:
            process_time = time.time() - start_time
            logger.error(
                f"{request.method} {request.url.path} - Error - {process_time:.3f}s",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "error": str(e),
                    "process_time": process_time
                },
                exc_info=True
            )
            raise

