from pydantic_settings import BaseSettings
from pydantic import Field
from typing import List
import os

class Settings(BaseSettings):
    # App
    APP_NAME: str = "SCHOLARIO"
    DEBUG: bool = Field(default=False, description="Debug mode - set to False in production")
    ENVIRONMENT: str = Field(default="development", description="Environment: development, staging, production")
    
    # CORS
    ALLOWED_ORIGINS: List[str] = Field(
        default=["http://localhost:3000"],
        description="Allowed CORS origins. Use comma-separated values in .env"
    )
    
    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = Field(default=True, description="Enable rate limiting")
    RATE_LIMIT_PER_MINUTE: int = Field(default=60, description="Requests per minute per IP")
    RATE_LIMIT_PER_HOUR: int = Field(default=1000, description="Requests per hour per IP")
    
    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/ncert_agent"
    
    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    
    # LLM Provider (MAIN CHANGE: Use Ollama instead of OpenAI)
    LLM_PROVIDER: str = "ollama"  # "openai" or "ollama"
    
    # Ollama Settings (LOCAL LLM)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b-instruct"  # 7B instruct model for better instruction following
    OLLAMA_TIMEOUT: int = 180  # seconds (3 minutes) - 7B models can be slow, especially on first load
    OLLAMA_CONNECTION_TIMEOUT: int = 5  # seconds for connection checks
    
    # OpenAI (Fallback - Optional)
    OPENAI_API_KEY: str = ""  # Not needed when using Ollama
    OPENAI_MODEL: str = "gpt-4-turbo-preview"
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    
    # Embeddings Provider
    EMBEDDINGS_PROVIDER: str = "local"  # "openai" | "local" (using local for free)
    LOCAL_EMBEDDINGS_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    LOCAL_EMBEDDINGS_MODEL_PATH: str = "./models/embeddings/ncert-miniLM"
    
    # Vector DB
    FAISS_INDEX_PATH: str = "./data/faiss_index"
    EMBEDDING_DIMENSION: int = 1536
    
    # File Upload
    UPLOAD_DIR: str = "./data/uploads"
    MAX_UPLOAD_SIZE: int = 50 * 1024 * 1024  # 50MB
    
    # NCERT Documents
    NCERT_DOCS_PATH: str = "./data/ncert_books"
    
    # GPU Settings
    USE_GPU: bool = True
    CUDA_DEVICE: int = 0
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()

# Create necessary directories
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.FAISS_INDEX_PATH, exist_ok=True)
os.makedirs(settings.NCERT_DOCS_PATH, exist_ok=True)

