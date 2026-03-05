"""
Role-Based Access Control (RBAC) System
Simulates enterprise IAM with role hierarchy and document access control
"""
from typing import List, Optional, Callable
from functools import wraps
from fastapi import HTTPException, status, Depends
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.document import Document
from app.config import settings
from app.auth.jwt_handler import get_current_user


class RBACMiddleware:
    """
    Role-Based Access Control middleware
    Implements enterprise-grade access control patterns
    """
    
    @staticmethod
    def get_role_level(role: str) -> int:
        """Get numeric level for a role"""
        return settings.ROLE_HIERARCHY.get(role.lower(), 0)
    
    @staticmethod
    def can_access_role(user_role: str, required_role: str) -> bool:
        """
        Check if user role can access a resource requiring a specific role
        Higher roles can access lower role resources
        """
        user_level = RBACMiddleware.get_role_level(user_role)
        required_level = RBACMiddleware.get_role_level(required_role)
        return user_level >= required_level
    
    @staticmethod
    def check_classification_access(user: User, classification: str) -> bool:
        """
        Check if user can access a document classification level
        
        Access rules:
        - Admin: All levels (public, internal, confidential, restricted)
        - IT: Up to confidential
        - Employee: Up to internal only
        """
        classification_map = {
            UserRole.ADMIN.value: ["public", "internal", "confidential", "restricted"],
            UserRole.IT.value: ["public", "internal", "confidential"],
            UserRole.EMPLOYEE.value: ["public", "internal"]
        }
        
        allowed = classification_map.get(user.role, ["public"])
        return classification.lower() in allowed
    
    @staticmethod
    def check_department_access(user: User, document: Document) -> bool:
        """
        Check if user's department has access to document
        Empty department_access means all departments can access
        """
        if not document.department_access:
            return True
        return user.department in document.department_access
    
    @staticmethod
    def check_role_access(user: User, document: Document) -> bool:
        """
        Check if user's role has explicit access to document
        Empty role_access means use classification-based access
        """
        if not document.role_access:
            return True
        return user.role in document.role_access


def require_role(allowed_roles: List[str]):
    """
    Dependency factory for role-based route protection
    
    Usage:
        @router.get("/admin-only")
        async def admin_route(user: User = Depends(require_role(["admin"]))):
            return {"message": "Admin access granted"}
    """
    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        # Normalize roles for comparison
        user_role = current_user.role.lower()
        normalized_allowed = [r.lower() for r in allowed_roles]
        
        # Check direct role match
        if user_role in normalized_allowed:
            return current_user
        
        # Check if user has higher role that grants access
        user_level = RBACMiddleware.get_role_level(user_role)
        for role in normalized_allowed:
            if user_level > RBACMiddleware.get_role_level(role):
                return current_user
        
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. Required roles: {allowed_roles}. Your role: {current_user.role}"
        )
    
    return role_checker


def check_document_access(user: User, document: Document) -> bool:
    """
    Comprehensive document access check
    Combines classification, department, and role checks
    
    Returns True if user can access the document
    """
    # Check classification level
    if not RBACMiddleware.check_classification_access(user, document.classification):
        return False
    
    # Check department access
    if not RBACMiddleware.check_department_access(user, document):
        return False
    
    # Check role access
    if not RBACMiddleware.check_role_access(user, document):
        return False
    
    return True


def get_accessible_documents_query(user: User, db: Session):
    """
    Build a query that filters documents based on user access
    
    Returns a SQLAlchemy query with appropriate filters
    """
    from sqlalchemy import or_
    
    base_query = db.query(Document)
    
    # Admin sees everything
    if user.role == UserRole.ADMIN.value:
        return base_query
    
    # Build classification filter based on role
    if user.role == UserRole.IT.value:
        allowed_classifications = ["public", "internal", "confidential"]
    else:  # Employee
        allowed_classifications = ["public", "internal"]
    
    # Apply filters
    query = base_query.filter(
        Document.classification.in_(allowed_classifications)
    )
    
    # Further filter by department if document has department restrictions
    query = query.filter(
        or_(
            Document.department_access == [],
            Document.department_access.contains([user.department])
        )
    )
    
    return query


# Audit logging decorator
def audit_access(action: str):
    """
    Decorator to log access attempts for compliance
    
    Usage:
        @audit_access("view_document")
        async def view_doc(doc_id: int):
            ...
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract user from kwargs or args
            user = kwargs.get('current_user') or kwargs.get('user')
            
            # Log access attempt
            import logging
            logger = logging.getLogger("audit")
            logger.info(f"ACCESS: {action} by {user.username if user else 'unknown'} - {func.__name__}")
            
            return await func(*args, **kwargs)
        return wrapper
    return decorator
