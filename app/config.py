"""
Configuration settings for Enterprise AI Security Copilot
"""
import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support"""
    
    # Application
    APP_NAME: str = "Enterprise AI Security Copilot"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # Security
    SECRET_KEY: str = "your-super-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # Database
    DATABASE_URL: str = "sqlite:///./data/enterprise_ai.db"
    
    # Vector Store
    VECTOR_STORE_PATH: str = "./data/vector_store"
    EMBEDDING_DIMENSION: int = 384  # Sentence transformers default
    
    # Document Storage
    UPLOAD_DIR: str = "./data/uploads"
    ALLOWED_EXTENSIONS: List[str] = [".pdf", ".txt", ".docx", ".md"]
    MAX_FILE_SIZE_MB: int = 10
    
    # LLM Settings (Mock mode by default)
    LLM_MODE: str = "mock"  # Options: "mock", "openai", "huggingface"
    OPENAI_API_KEY: str = ""
    
    # Role Hierarchy (higher number = more access)
    ROLE_HIERARCHY: dict = {
        "employee": 1,
        "it": 2,
        "admin": 3
    }
    
    # Document Classification Levels
    CLASSIFICATION_LEVELS: dict = {
        "public": 1,
        "internal": 2,
        "confidential": 3,
        "restricted": 4
    }
    
    class Config:
        env_file = ".env"
        extra = "allow"


# Create directories
def init_directories():
    """Initialize required directories"""
    dirs = [
        Path("./data"),
        Path("./data/uploads"),
        Path("./data/vector_store"),
        Path("./logs")
    ]
    for dir_path in dirs:
        dir_path.mkdir(parents=True, exist_ok=True)


settings = Settings()
