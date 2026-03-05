"""
Enterprise AI Security Copilot - Main Application
FastAPI application with all routes and middleware
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import logging
import time
import os

from app.config import settings, init_directories
from app.database import init_db
from app.auth.routes import router as auth_router
from app.api.documents import router as documents_router
from app.api.chat import router as chat_router
from app.workflows.routes import router as workflows_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    logger.info("Starting Enterprise AI Security Copilot...")
    init_directories()
    init_db()
    logger.info("Database initialized")
    yield
    # Shutdown
    logger.info("Shutting down...")


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    description="""
## Enterprise AI Security Copilot

A production-ready internal AI platform featuring:

### 🔐 Security Features
- **JWT Authentication** - Secure token-based auth
- **Role-Based Access Control** - Admin, IT, Employee roles
- **Document Classification** - Public, Internal, Confidential, Restricted

### 📚 RAG Knowledge Assistant
- **Document Ingestion** - Upload PDFs, TXT, DOCX, and Markdown
- **Vector Embeddings** - Semantic search with FAISS
- **Access-Controlled Answers** - Users only see authorized content

### 🤖 AI Workflow Automation
- **Request Classification** - AI categorizes and prioritizes requests
- **Risk Assessment** - Automated risk scoring
- **Auto-Approval** - Low-risk requests auto-processed
- **Compliance Monitoring** - PII detection and security scanning

### 📊 Enterprise Features
- **Audit Logging** - Complete action trail
- **Multi-tenant Ready** - Department-based access
- **Production Ready** - Docker, Nginx, HTTPS configs included
    """,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests with timing"""
    start_time = time.time()
    
    response = await call_next(request)
    
    process_time = (time.time() - start_time) * 1000
    logger.info(
        f"{request.method} {request.url.path} - "
        f"Status: {response.status_code} - "
        f"Time: {process_time:.2f}ms"
    )
    
    response.headers["X-Process-Time"] = f"{process_time:.2f}ms"
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions"""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "type": type(exc).__name__
        }
    )


# Include routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(documents_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(workflows_router, prefix="/api/v1")


# Health check endpoint
@app.get("/health", tags=["Health"])
async def health_check():
    """Application health check"""
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_mode": settings.LLM_MODE
    }


# Static files directory
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

# Root endpoint - serve frontend
@app.get("/", tags=["Root"])
async def root():
    """Serve the web frontend"""
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


# API info endpoint
@app.get("/api/v1", tags=["API"])
async def api_info():
    """API information and available endpoints"""
    return {
        "api_version": "v1",
        "endpoints": {
            "auth": {
                "register": "POST /api/v1/auth/register",
                "login": "POST /api/v1/auth/login",
                "me": "GET /api/v1/auth/me"
            },
            "documents": {
                "upload": "POST /api/v1/documents/upload",
                "list": "GET /api/v1/documents/",
                "get": "GET /api/v1/documents/{id}",
                "scan": "POST /api/v1/documents/{id}/scan"
            },
            "chat": {
                "query": "POST /api/v1/chat/query",
                "conversation": "POST /api/v1/chat/conversation/{id}/message"
            },
            "workflows": {
                "create": "POST /api/v1/workflows/requests",
                "list": "GET /api/v1/workflows/requests",
                "update_status": "PUT /api/v1/workflows/requests/{id}/status",
                "dashboard": "GET /api/v1/workflows/dashboard/stats"
            }
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG
    )
