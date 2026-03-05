"""
Workflow models for AI automation
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from app.database import Base


class RequestType(str, enum.Enum):
    """Types of workflow requests"""
    ACCESS_REQUEST = "access_request"
    DOCUMENT_REVIEW = "document_review"
    COMPLIANCE_CHECK = "compliance_check"
    IT_SUPPORT = "it_support"
    GENERAL = "general"


class RequestStatus(str, enum.Enum):
    """Workflow request status"""
    PENDING = "pending"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    ESCALATED = "escalated"


class UrgencyLevel(str, enum.Enum):
    """AI-classified urgency levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class WorkflowRequest(Base):
    """Workflow automation requests"""
    __tablename__ = "workflow_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Request details
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    request_type = Column(String(50), default=RequestType.GENERAL.value)
    
    # Status and processing
    status = Column(String(50), default=RequestStatus.PENDING.value)
    
    # AI Classification
    ai_urgency = Column(String(50), nullable=True)  # AI-determined urgency
    ai_category = Column(String(100), nullable=True)  # AI-determined category
    ai_summary = Column(Text, nullable=True)  # AI-generated summary
    ai_recommendation = Column(Text, nullable=True)  # AI recommendation
    risk_score = Column(Integer, default=0)  # 0-100 risk assessment
    
    # Extra data (renamed from 'metadata' which is reserved in SQLAlchemy)
    extra_data = Column(JSON, default=dict)
    
    # Assignment
    assigned_to = Column(String(255), nullable=True)
    assigned_department = Column(String(100), nullable=True)
    
    # Requester
    requester_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    
    # Relationships
    requester = relationship("User", back_populates="workflow_requests")
    logs = relationship("WorkflowLog", back_populates="request", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<WorkflowRequest {self.id}: {self.title} [{self.status}]>"


class WorkflowLog(Base):
    """Audit log for workflow actions"""
    __tablename__ = "workflow_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(Integer, ForeignKey("workflow_requests.id"), nullable=False)
    
    # Log details
    action = Column(String(100), nullable=False)
    actor = Column(String(255), nullable=False)  # User or "AI_AGENT"
    details = Column(Text, nullable=True)
    
    # Previous and new state
    previous_status = Column(String(50), nullable=True)
    new_status = Column(String(50), nullable=True)
    
    # Timestamp
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    request = relationship("WorkflowRequest", back_populates="logs")
    
    def __repr__(self):
        return f"<WorkflowLog {self.action} by {self.actor}>"
