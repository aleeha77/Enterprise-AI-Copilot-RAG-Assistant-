"""
User model with role-based access control
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Enum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

from app.database import Base


class UserRole(str, enum.Enum):
    """User roles for RBAC"""
    EMPLOYEE = "employee"
    IT = "it"
    ADMIN = "admin"


class User(Base):
    """User model with enterprise IAM simulation"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    
    # Role-based access
    role = Column(String(50), default=UserRole.EMPLOYEE.value)
    department = Column(String(100), default="General")
    
    # Account status
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)
    
    # Relationships
    documents = relationship("Document", back_populates="owner")
    workflow_requests = relationship("WorkflowRequest", back_populates="requester")
    
    def __repr__(self):
        return f"<User {self.username} ({self.role})>"
    
    @property
    def access_level(self) -> int:
        """Get numeric access level for comparison"""
        from app.config import settings
        return settings.ROLE_HIERARCHY.get(self.role, 1)
    
    def can_access_classification(self, classification: str) -> bool:
        """Check if user can access a document classification"""
        from app.config import settings
        doc_level = settings.CLASSIFICATION_LEVELS.get(classification, 1)
        
        # Admin can access everything
        if self.role == UserRole.ADMIN.value:
            return True
        
        # IT can access up to confidential
        if self.role == UserRole.IT.value:
            return doc_level <= 3
        
        # Employee can only access public and internal
        return doc_level <= 2
