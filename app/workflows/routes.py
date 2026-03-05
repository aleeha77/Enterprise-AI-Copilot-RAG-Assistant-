"""
Workflow automation API routes
"""
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db
from app.models.user import User, UserRole
from app.models.workflow import WorkflowRequest, WorkflowLog, RequestStatus, RequestType
from app.auth.jwt_handler import get_current_user
from app.auth.rbac import require_role
from app.workflows.agent import WorkflowAgent, ComplianceMonitor

router = APIRouter(prefix="/workflows", tags=["Workflows"])


# Initialize agent
workflow_agent = WorkflowAgent()


# Pydantic schemas
class WorkflowRequestCreate(BaseModel):
    """Schema for creating a workflow request"""
    title: str = Field(..., min_length=5, max_length=255)
    description: str = Field(..., min_length=10)
    request_type: Optional[str] = RequestType.GENERAL.value
    extra_data: Optional[dict] = {}
    
    class Config:
        json_schema_extra = {
            "example": {
                "title": "Request access to HR documents",
                "description": "I need access to the employee onboarding materials for new hire training. This is urgent as we have new employees starting Monday.",
                "request_type": "access_request"
            }
        }


class WorkflowRequestResponse(BaseModel):
    """Response schema for workflow requests"""
    id: int
    title: str
    description: str
    request_type: str
    status: str
    ai_urgency: Optional[str]
    ai_category: Optional[str]
    ai_summary: Optional[str]
    ai_recommendation: Optional[str]
    risk_score: int
    assigned_department: Optional[str]
    requester_id: int
    created_at: datetime
    
    class Config:
        from_attributes = True


class WorkflowLogResponse(BaseModel):
    """Response schema for workflow logs"""
    id: int
    action: str
    actor: str
    details: Optional[str]
    previous_status: Optional[str]
    new_status: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True


class StatusUpdate(BaseModel):
    """Schema for updating request status"""
    status: str = Field(..., pattern="^(pending|in_review|approved|rejected|completed|escalated)$")
    comment: Optional[str] = None


# Routes
@router.post("/requests", response_model=WorkflowRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_request(
    request_data: WorkflowRequestCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create a new workflow request
    
    The AI agent will automatically:
    - Classify urgency
    - Categorize the request
    - Calculate risk score
    - Route to appropriate department
    - Generate recommendations
    """
    # Create request
    new_request = WorkflowRequest(
        title=request_data.title,
        description=request_data.description,
        request_type=request_data.request_type,
        extra_data=request_data.extra_data,
        requester_id=current_user.id,
        status=RequestStatus.PENDING.value
    )
    
    db.add(new_request)
    db.commit()
    db.refresh(new_request)
    
    # Process with AI agent
    processed_request, classification = workflow_agent.process_request(new_request, db)
    
    # Attempt auto-approval for low risk
    auto_approved, reason = workflow_agent.auto_approve(processed_request, db)
    
    return processed_request


@router.get("/requests", response_model=List[WorkflowRequestResponse])
async def list_requests(
    status_filter: Optional[str] = None,
    request_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List workflow requests
    
    - Regular users see only their own requests
    - IT/Admin users see all requests
    """
    query = db.query(WorkflowRequest)
    
    # Filter by user unless admin/IT
    if current_user.role not in [UserRole.ADMIN.value, UserRole.IT.value]:
        query = query.filter(WorkflowRequest.requester_id == current_user.id)
    
    # Apply filters
    if status_filter:
        query = query.filter(WorkflowRequest.status == status_filter)
    if request_type:
        query = query.filter(WorkflowRequest.request_type == request_type)
    
    return query.order_by(WorkflowRequest.created_at.desc()).all()


@router.get("/requests/{request_id}", response_model=WorkflowRequestResponse)
async def get_request(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a specific workflow request"""
    request = db.query(WorkflowRequest).filter(WorkflowRequest.id == request_id).first()
    
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    
    # Check access
    if current_user.role not in [UserRole.ADMIN.value, UserRole.IT.value]:
        if request.requester_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied")
    
    return request


@router.put("/requests/{request_id}/status", response_model=WorkflowRequestResponse)
async def update_request_status(
    request_id: int,
    status_update: StatusUpdate,
    current_user: User = Depends(require_role(["it", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Update workflow request status (IT/Admin only)
    
    All status changes are logged for audit trail
    """
    request = db.query(WorkflowRequest).filter(WorkflowRequest.id == request_id).first()
    
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    
    previous_status = request.status
    request.status = status_update.status
    
    if status_update.status in [RequestStatus.APPROVED.value, RequestStatus.REJECTED.value, RequestStatus.COMPLETED.value]:
        request.resolved_at = datetime.utcnow()
    
    # Log the action
    log = WorkflowLog(
        request_id=request.id,
        action=f"STATUS_UPDATE",
        actor=current_user.username,
        details=status_update.comment,
        previous_status=previous_status,
        new_status=status_update.status
    )
    db.add(log)
    
    db.commit()
    db.refresh(request)
    
    return request


@router.get("/requests/{request_id}/logs", response_model=List[WorkflowLogResponse])
async def get_request_logs(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get audit logs for a workflow request
    
    Shows complete history of all actions taken
    """
    request = db.query(WorkflowRequest).filter(WorkflowRequest.id == request_id).first()
    
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    
    # Check access
    if current_user.role not in [UserRole.ADMIN.value, UserRole.IT.value]:
        if request.requester_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied")
    
    return db.query(WorkflowLog).filter(
        WorkflowLog.request_id == request_id
    ).order_by(WorkflowLog.created_at.desc()).all()


@router.post("/requests/{request_id}/escalate", response_model=WorkflowRequestResponse)
async def escalate_request(
    request_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Escalate a workflow request
    
    Marks request for priority review
    """
    request = db.query(WorkflowRequest).filter(WorkflowRequest.id == request_id).first()
    
    if not request:
        raise HTTPException(status_code=404, detail="Request not found")
    
    previous_status = request.status
    request.status = RequestStatus.ESCALATED.value
    
    log = WorkflowLog(
        request_id=request.id,
        action="ESCALATED",
        actor=current_user.username,
        details="Request escalated for priority review",
        previous_status=previous_status,
        new_status=RequestStatus.ESCALATED.value
    )
    db.add(log)
    
    db.commit()
    db.refresh(request)
    
    return request


@router.get("/dashboard/stats")
async def get_workflow_stats(
    current_user: User = Depends(require_role(["it", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Get workflow dashboard statistics (IT/Admin only)
    """
    total = db.query(WorkflowRequest).count()
    pending = db.query(WorkflowRequest).filter(WorkflowRequest.status == RequestStatus.PENDING.value).count()
    in_review = db.query(WorkflowRequest).filter(WorkflowRequest.status == RequestStatus.IN_REVIEW.value).count()
    approved = db.query(WorkflowRequest).filter(WorkflowRequest.status == RequestStatus.APPROVED.value).count()
    rejected = db.query(WorkflowRequest).filter(WorkflowRequest.status == RequestStatus.REJECTED.value).count()
    escalated = db.query(WorkflowRequest).filter(WorkflowRequest.status == RequestStatus.ESCALATED.value).count()
    
    # High risk requests
    high_risk = db.query(WorkflowRequest).filter(WorkflowRequest.risk_score >= 70).count()
    
    # Average processing time (for resolved requests)
    from sqlalchemy import func
    
    return {
        "total_requests": total,
        "by_status": {
            "pending": pending,
            "in_review": in_review,
            "approved": approved,
            "rejected": rejected,
            "escalated": escalated
        },
        "high_risk_requests": high_risk,
        "resolution_rate": round((approved + rejected) / total * 100, 1) if total > 0 else 0
    }
