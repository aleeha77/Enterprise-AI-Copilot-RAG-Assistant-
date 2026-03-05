"""
Document management API routes
Handles document upload, indexing, and retrieval
"""
import os
import shutil
from typing import List, Optional
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db
from app.models.user import User, UserRole
from app.models.document import Document, DocumentChunk, DocumentClassification, DocumentType
from app.auth.jwt_handler import get_current_user
from app.auth.rbac import require_role, check_document_access
from app.rag.document_loader import DocumentLoader
from app.rag.chat import RAGChatbot
from app.workflows.agent import ComplianceMonitor
from app.config import settings, init_directories

router = APIRouter(prefix="/documents", tags=["Documents"])

# Initialize services
document_loader = DocumentLoader()
rag_chatbot = RAGChatbot()
compliance_monitor = ComplianceMonitor()


# Pydantic schemas
class DocumentResponse(BaseModel):
    """Response schema for documents"""
    id: int
    title: str
    filename: str
    classification: str
    document_type: str
    description: Optional[str]
    tags: List[str]
    file_size: int
    is_processed: str
    chunk_count: int
    owner_id: Optional[int]
    created_at: datetime
    
    class Config:
        from_attributes = True


class DocumentCreate(BaseModel):
    """Schema for document metadata"""
    title: str = Field(..., min_length=3, max_length=255)
    classification: str = DocumentClassification.INTERNAL.value
    document_type: str = DocumentType.GENERAL.value
    description: Optional[str] = None
    tags: List[str] = []
    department_access: List[str] = []
    role_access: List[str] = []


class ComplianceScanResponse(BaseModel):
    """Response for compliance scan"""
    document_id: int
    is_compliant: bool
    risk_level: str
    issues_count: int
    issues: List[dict]
    recommendations: List[str]


# Ensure directories exist
init_directories()


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(...),
    classification: str = Form(DocumentClassification.INTERNAL.value),
    document_type: str = Form(DocumentType.GENERAL.value),
    description: str = Form(None),
    tags: str = Form(""),  # Comma-separated
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Upload and process a document
    
    - Saves file to storage
    - Extracts text content
    - Chunks document
    - Generates embeddings
    - Indexes in vector store
    """
    # Validate file extension
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type {file_ext} not allowed. Allowed: {settings.ALLOWED_EXTENSIONS}"
        )
    
    # Check classification permission
    if classification in ["confidential", "restricted"]:
        if current_user.role not in [UserRole.ADMIN.value, UserRole.IT.value]:
            raise HTTPException(
                status_code=403,
                detail="Only IT/Admin can upload confidential/restricted documents"
            )
    
    # Save file
    upload_path = Path(settings.UPLOAD_DIR)
    upload_path.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{timestamp}_{file.filename}"
    file_path = upload_path / safe_filename
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Get file size
    file_size = os.path.getsize(file_path)
    
    # Create document record
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    
    document = Document(
        title=title,
        filename=file.filename,
        file_path=str(file_path),
        classification=classification,
        document_type=document_type,
        description=description,
        tags=tag_list,
        file_size=file_size,
        mime_type=file.content_type,
        owner_id=current_user.id,
        is_processed="processing"
    )
    
    db.add(document)
    db.commit()
    db.refresh(document)
    
    try:
        # Process document
        content, chunk_data_list = document_loader.process_document(str(file_path))
        
        # Create chunk records
        chunks = []
        for chunk_data in chunk_data_list:
            chunk = DocumentChunk(
                document_id=document.id,
                content=chunk_data.content,
                chunk_index=chunk_data.chunk_index,
                section=chunk_data.section
            )
            db.add(chunk)
            chunks.append(chunk)
        
        db.commit()
        
        # Refresh to get IDs
        for chunk in chunks:
            db.refresh(chunk)
        
        # Index in vector store
        rag_chatbot.index_document(document, chunks)
        
        # Update document status
        document.is_processed = "completed"
        document.chunk_count = len(chunks)
        db.commit()
        
    except Exception as e:
        document.is_processed = "failed"
        db.commit()
        raise HTTPException(status_code=500, detail=f"Error processing document: {str(e)}")
    
    db.refresh(document)
    return document


@router.get("/", response_model=List[DocumentResponse])
async def list_documents(
    classification: Optional[str] = None,
    document_type: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List documents accessible to the current user
    
    - Applies role-based access filtering
    - Filters by classification if user lacks permission
    """
    query = db.query(Document)
    
    # Get allowed classifications based on role
    if current_user.role == UserRole.ADMIN.value:
        allowed = ["public", "internal", "confidential", "restricted"]
    elif current_user.role == UserRole.IT.value:
        allowed = ["public", "internal", "confidential"]
    else:
        allowed = ["public", "internal"]
    
    query = query.filter(Document.classification.in_(allowed))
    
    # Apply optional filters
    if classification:
        if classification in allowed:
            query = query.filter(Document.classification == classification)
    
    if document_type:
        query = query.filter(Document.document_type == document_type)
    
    if search:
        query = query.filter(
            Document.title.ilike(f"%{search}%") | 
            Document.description.ilike(f"%{search}%")
        )
    
    return query.order_by(Document.created_at.desc()).all()


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific document with access check"""
    document = db.query(Document).filter(Document.id == document_id).first()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if not check_document_access(current_user, document):
        raise HTTPException(status_code=403, detail="Access denied to this document")
    
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    current_user: User = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    """Delete a document (Admin only)"""
    document = db.query(Document).filter(Document.id == document_id).first()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Delete file
    if os.path.exists(document.file_path):
        os.remove(document.file_path)
    
    # Delete from database (chunks deleted via cascade)
    db.delete(document)
    db.commit()


@router.post("/{document_id}/scan", response_model=ComplianceScanResponse)
async def scan_document_compliance(
    document_id: int,
    current_user: User = Depends(require_role(["it", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Run compliance scan on a document (IT/Admin only)
    
    Checks for:
    - PII (SSN, credit cards, emails, phones)
    - Sensitive content
    - Security risks
    - Classification mismatches
    """
    document = db.query(Document).filter(Document.id == document_id).first()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # Load content
    try:
        content = document_loader.load_file(document.file_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading document: {str(e)}")
    
    # Run compliance scan
    result = compliance_monitor.scan_document(content, document)
    
    return ComplianceScanResponse(
        document_id=document.id,
        is_compliant=result.is_compliant,
        risk_level=result.risk_level,
        issues_count=len(result.issues),
        issues=result.issues,
        recommendations=result.recommendations
    )


@router.get("/stats/overview")
async def get_document_stats(
    current_user: User = Depends(require_role(["it", "admin"])),
    db: Session = Depends(get_db)
):
    """Get document statistics (IT/Admin only)"""
    total = db.query(Document).count()
    
    by_classification = {
        "public": db.query(Document).filter(Document.classification == "public").count(),
        "internal": db.query(Document).filter(Document.classification == "internal").count(),
        "confidential": db.query(Document).filter(Document.classification == "confidential").count(),
        "restricted": db.query(Document).filter(Document.classification == "restricted").count()
    }
    
    by_type = {
        "policy": db.query(Document).filter(Document.document_type == "policy").count(),
        "compliance": db.query(Document).filter(Document.document_type == "compliance").count(),
        "sop": db.query(Document).filter(Document.document_type == "sop").count(),
        "hr": db.query(Document).filter(Document.document_type == "hr").count(),
        "technical": db.query(Document).filter(Document.document_type == "technical").count(),
        "general": db.query(Document).filter(Document.document_type == "general").count()
    }
    
    total_chunks = db.query(DocumentChunk).count()
    
    return {
        "total_documents": total,
        "total_chunks": total_chunks,
        "by_classification": by_classification,
        "by_type": by_type,
        "vector_store_stats": rag_chatbot.vector_store.get_stats()
    }
