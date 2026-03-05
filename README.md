# Enterprise AI Security Copilot

A **production-ready internal AI platform** built with FastAPI, featuring RAG-based knowledge assistant, role-based access control, workflow automation, and compliance monitoring.

> **Zero heavy dependencies required** - Works on low-spec PCs with ~200MB disk space. Uses mock LLM mode by default (easily swap to OpenAI/HuggingFace later).

## Features

### 1. RAG-Based Knowledge Assistant
- Upload internal documents (PDF, TXT, DOCX, Markdown)
- Automatic text extraction and chunking
- Vector embeddings for semantic search
- Access-controlled answers (users only see authorized content)

### 2. Role-Based Access Control (IAM Simulation)
- **Admin**: Full access to all documents and features
- **IT**: Access to confidential documents, workflow management
- **Employee**: Access to public and internal documents only
- JWT authentication with secure token handling
- Department-based access restrictions

### 3. AI Workflow Automation Agent
- Automatic request classification (urgency, category)
- Risk assessment scoring (0-100)
- Auto-approval for low-risk requests
- Intelligent routing to appropriate departments
- Complete audit trail logging

### 4. Compliance Monitoring
- PII detection (SSN, credit cards, emails, phones)
- Sensitive content scanning
- Security risk identification
- Classification mismatch alerts

### 5. Production Ready
- Docker & docker-compose configs
- Nginx reverse proxy with rate limiting
- HTTPS-ready configuration
- Health checks and logging

## Quick Start

### Prerequisites
- Python 3.9+
- ~200MB disk space

### Installation

```bash
# Clone and enter directory
cd enterprise_ai_copilot

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
copy .env.example .env   # Windows
cp .env.example .env     # Linux/Mac

# Run the application
uvicorn app.main:app --reload
```

### Access the API
- **API Docs**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Health Check**: http://localhost:8000/health

## API Usage Examples

### 1. Register & Login

```bash
# Register a new user
curl -X POST "http://localhost:8000/api/v1/auth/register" \
  -H "Content-Type: application/json" \
  -d '{
    "email": "john@company.com",
    "username": "johndoe",
    "password": "securepass123",
    "department": "Engineering"
  }'

# Login
curl -X POST "http://localhost:8000/api/v1/auth/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=johndoe&password=securepass123"
```

### 2. Upload Documents

```bash
# Upload a document
curl -X POST "http://localhost:8000/api/v1/documents/upload" \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -F "file=@policy.pdf" \
  -F "title=Company Policy 2024" \
  -F "classification=internal" \
  -F "document_type=policy" \
  -F "tags=policy,hr,2024"
```

### 3. Chat with Knowledge Base

```bash
# Ask a question
curl -X POST "http://localhost:8000/api/v1/chat/query" \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"message": "What is the remote work policy?"}'
```

### 4. Submit Workflow Request

```bash
# Submit access request
curl -X POST "http://localhost:8000/api/v1/workflows/requests" \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Access to HR Documents",
    "description": "I need urgent access to onboarding materials for new hire training starting Monday.",
    "request_type": "access_request"
  }'
```

## Project Structure

```
enterprise_ai_copilot/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   ├── config.py            # Configuration
│   ├── database.py          # SQLite setup
│   ├── models/              # Database models
│   │   ├── user.py          # User with roles
│   │   ├── document.py      # Documents & chunks
│   │   └── workflow.py      # Workflow requests
│   ├── auth/                # Authentication
│   │   ├── jwt_handler.py   # JWT utilities
│   │   ├── rbac.py          # Access control
│   │   └── routes.py        # Auth endpoints
│   ├── rag/                 # RAG system
│   │   ├── document_loader.py
│   │   ├── embeddings.py    # Vector embeddings
│   │   ├── vector_store.py  # FAISS/Python store
│   │   └── chat.py          # Chatbot logic
│   ├── workflows/           # Automation
│   │   ├── agent.py         # AI workflow agent
│   │   └── routes.py        # Workflow endpoints
│   └── api/                 # API routes
│       ├── documents.py
│       └── chat.py
├── data/                    # Data storage
│   ├── uploads/
│   └── vector_store/
├── Dockerfile
├── docker-compose.yml
├── nginx.conf
├── requirements.txt
└── README.md
```

## Configuration

Edit `.env` file:

```env
# Security (CHANGE IN PRODUCTION!)
SECRET_KEY=your-super-secret-key

# LLM Mode
LLM_MODE=mock          # Options: mock, openai

# OpenAI (if using LLM_MODE=openai)
OPENAI_API_KEY=sk-...

# Debug
DEBUG=true
```

## Docker Deployment

```bash
# Build and run
docker-compose up -d

# With nginx (production)
docker-compose --profile production up -d

# View logs
docker-compose logs -f api
```

## Role Permissions

| Feature | Employee | IT | Admin |
|---------|----------|-----|-------|
| View public docs | ✓ | ✓ | ✓ |
| View internal docs | ✓ | ✓ | ✓ |
| View confidential docs | ✗ | ✓ | ✓ |
| View restricted docs | ✗ | ✗ | ✓ |
| Upload documents | ✓ | ✓ | ✓ |
| Upload restricted | ✗ | ✓ | ✓ |
| Compliance scan | ✗ | ✓ | ✓ |
| Manage workflows | ✗ | ✓ | ✓ |
| Manage users | ✗ | ✗ | ✓ |

## Upgrading to Production LLM

### Option 1: OpenAI

```bash
pip install openai
```

Edit `.env`:
```env
LLM_MODE=openai
OPENAI_API_KEY=sk-your-key
```

### Option 2: Sentence Transformers (Local)

```bash
pip install sentence-transformers
```

Edit `.env`:
```env
LLM_MODE=sentence_transformers
```

### Option 3: FAISS for Vector Search

```bash
pip install faiss-cpu
```

The system automatically uses FAISS when available.

## What This Demonstrates

This project showcases expertise in:

- **RAG Pipelines**: Document ingestion, chunking, embedding, retrieval
- **Vector Databases**: FAISS integration with pure Python fallback
- **LLM Integration**: Mock mode + easy OpenAI swap
- **Secure Backend APIs**: FastAPI with JWT authentication
- **Enterprise IAM**: Role-based access control simulation
- **AI Agents**: Workflow automation with classification and routing
- **Compliance Tools**: PII detection, security scanning
- **Production Deployment**: Docker, Nginx, HTTPS configs
- **Clean Architecture**: Modular, maintainable code structure

## License

MIT License - Use freely for your portfolio!

---

Built as an **Enterprise AI Security Copilot** portfolio project demonstrating production-ready AI platform development.
