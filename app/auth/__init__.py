"""Auth package"""
from app.auth.jwt_handler import create_access_token, verify_token, get_password_hash, verify_password
from app.auth.rbac import RBACMiddleware, require_role, check_document_access

__all__ = [
    "create_access_token", 
    "verify_token", 
    "get_password_hash", 
    "verify_password",
    "RBACMiddleware",
    "require_role",
    "check_document_access"
]
