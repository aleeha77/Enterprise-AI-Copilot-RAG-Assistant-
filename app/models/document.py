"""
Document model for RAG system
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from app.database import Base


class DocumentClassification(str, enum.Enum):
    """Document security classification"""
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class DocumentType(str, enum.Enum):
    """Document type categories"""
    POLICY = "policy"
    COMPLIANCE = "compliance"
    SOP = "sop"  # Standard Operating Procedure
    HR = "hr"
    TECHNICAL = "technical"
    GENERAL = "general"


class Document(Base):
    """Document metadata and storage"""
    __tablename__ = "documents"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    
    # Classification and type
    classification = Column(String(50), default=DocumentClassification.INTERNAL.value)
    document_type = Column(String(50), default=DocumentType.GENERAL.value)
    
    # Metadata
    description = Column(Text, nullable=True)
    tags = Column(JSON, default=list)
    file_size = Column(Integer, default=0)
    mime_type = Column(String(100), nullable=True)
    
    # Access control
    department_access = Column(JSON, default=list)  # List of departments that can access
    role_access = Column(JSON, default=list)  # List of roles that can access
    
    # Processing status
    is_processed = Column(String(50), default="pending")  # pending, processing, completed, failed
    chunk_count = Column(Integer, default=0)
    
    # Ownership and timestamps
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    owner = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Document {self.title} [{self.classification}]>"


class DocumentChunk(Base):
    """Document chunks for vector storage"""
    __tablename__ = "document_chunks"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    
    # Content
    content = Column(Text, nullable=False)
    chunk_index = Column(Integer, default=0)
    
    # Metadata for retrieval
    page_number = Column(Integer, nullable=True)
    section = Column(String(255), nullable=True)
    
    # Vector store reference
    vector_id = Column(String(100), nullable=True)  # ID in FAISS
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    document = relationship("Document", back_populates="chunks")
    
    def __repr__(self):
        return f"<Chunk {self.id} of Document {self.document_id}>"
