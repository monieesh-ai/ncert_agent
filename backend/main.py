import warnings
# Suppress FutureWarnings from transformers library (PyTorch deprecation warnings)
# These warnings come from transformers using deprecated PyTorch functions
# They don't affect functionality and will be fixed in future library updates
warnings.filterwarnings("ignore", category=FutureWarning, module="transformers")
warnings.filterwarnings("ignore", message=".*torch.utils._pytree._register_pytree_node.*")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from contextlib import asynccontextmanager
import asyncio
import uvicorn

from api import chat
from core.config import settings
from core.logging_config import setup_logging, get_logger
from core.error_handler import (
    app_exception_handler,
    http_exception_handler,
    validation_exception_handler,
    general_exception_handler
)
from core.middleware import RateLimitMiddleware, LoggingMiddleware
from core.exceptions import AppException
from db.session import engine, Base
from services.ollama_manager import ollama_manager

# Setup logging
logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("🚀 Starting SCHOLARIO Backend...")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Debug mode: {settings.DEBUG}")
    
    try:
        # Test database connection before creating tables
        from sqlalchemy import text
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("✅ Database connection verified")
        Base.metadata.create_all(bind=engine)
        logger.info("✅ Database tables created")
    except Exception as e:
        logger.warning(f"⚠️  Database connection warning: {str(e)}")
        logger.warning("   Tables will be created on first request")
    
    # Check and start Ollama server if needed (async, non-blocking)
    if settings.LLM_PROVIDER == "ollama":
        try:
            # Start Ollama check/startup as background task
            # This runs asynchronously and won't block the app startup
            async def start_ollama_background():
                try:
                    await ollama_manager.ensure_ollama_running()
                except Exception as e:
                    logger.warning(f"⚠️  Ollama background startup failed: {e}")
            
            # Create background task - runs concurrently with app startup
            asyncio.create_task(start_ollama_background())
            logger.info("🔄 Checking Ollama server status in background...")
        except Exception as e:
            logger.warning(f"⚠️  Ollama startup check failed: {e}")
            logger.warning("   The application will continue, but LLM features may not work.")
    
    yield
    # Shutdown
    logger.info("👋 Shutting down...")
    
    # Stop Ollama if we started it (only if we're the one who started it)
    if ollama_manager.ollama_process:
        ollama_manager.stop_ollama_server()

app = FastAPI(
    title="SCHOLARIO API",
    description="AI-powered learning and teaching assistant for NCERT syllabus",
    version="1.0.0",
    lifespan=lifespan
)

# Add middleware (order matters - last added is first executed)
# Logging middleware should be first to log all requests
app.add_middleware(LoggingMiddleware)

# Rate limiting middleware
if settings.RATE_LIMIT_ENABLED:
    app.add_middleware(RateLimitMiddleware)
    logger.info(f"✅ Rate limiting enabled: {settings.RATE_LIMIT_PER_MINUTE}/min, {settings.RATE_LIMIT_PER_HOUR}/hour")

# CORS middleware - ensure Authorization header is allowed
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "Authorization", "Content-Type"],
    expose_headers=["*"],
)

# Add exception handlers
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

# Include routers
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])

@app.get("/")
async def root():
    return {
        "message": "SCHOLARIO API",
        "version": "1.0.0",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )

