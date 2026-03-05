"""
Sample data initialization script
Creates demo users, documents, and workflow requests
"""
import sys
sys.path.insert(0, '.')

from app.database import SessionLocal, init_db
from app.models.user import User, UserRole
from app.models.document import Document, DocumentChunk, DocumentClassification, DocumentType
from app.models.workflow import WorkflowRequest, RequestStatus, RequestType
from app.auth.jwt_handler import get_password_hash


def create_sample_data():
    """Create sample data for demo purposes"""
    init_db()
    db = SessionLocal()
    
    try:
        # Check if data exists
        if db.query(User).first():
            print("Sample data already exists!")
            return
        
        # Create users
        print("Creating sample users...")
        
        admin = User(
            email="admin@company.com",
            username="admin",
            hashed_password=get_password_hash("admin123"),
            role=UserRole.ADMIN.value,
            department="Executive",
            is_verified=True
        )
        
        it_user = User(
            email="it.security@company.com",
            username="itsupport",
            hashed_password=get_password_hash("itsupport123"),
            role=UserRole.IT.value,
            department="IT Security",
            is_verified=True
        )
        
        employee = User(
            email="employee@company.com",
            username="employee",
            hashed_password=get_password_hash("employee123"),
            role=UserRole.EMPLOYEE.value,
            department="Engineering",
            is_verified=True
        )
        
        db.add_all([admin, it_user, employee])
        db.commit()
        
        print(f"  - Admin: admin / admin123")
        print(f"  - IT: itsupport / itsupport123")
        print(f"  - Employee: employee / employee123")
        
        # Create sample documents
        print("\nCreating sample documents...")
        
        docs = [
            Document(
                title="Employee Handbook 2024",
                filename="employee_handbook.txt",
                file_path="./data/uploads/employee_handbook.txt",
                classification=DocumentClassification.PUBLIC.value,
                document_type=DocumentType.HR.value,
                description="Company policies and employee guidelines",
                tags=["hr", "policy", "handbook"],
                owner_id=admin.id
            ),
            Document(
                title="Remote Work Policy",
                filename="remote_work_policy.txt",
                file_path="./data/uploads/remote_work_policy.txt",
                classification=DocumentClassification.INTERNAL.value,
                document_type=DocumentType.POLICY.value,
                description="Guidelines for remote work arrangements",
                tags=["remote", "policy", "wfh"],
                owner_id=admin.id
            ),
            Document(
                title="Security Compliance Guidelines",
                filename="security_compliance.txt",
                file_path="./data/uploads/security_compliance.txt",
                classification=DocumentClassification.CONFIDENTIAL.value,
                document_type=DocumentType.COMPLIANCE.value,
                description="Security and compliance requirements",
                tags=["security", "compliance", "audit"],
                owner_id=it_user.id
            ),
            Document(
                title="Executive Strategy 2025",
                filename="executive_strategy.txt",
                file_path="./data/uploads/executive_strategy.txt",
                classification=DocumentClassification.RESTRICTED.value,
                document_type=DocumentType.GENERAL.value,
                description="Confidential strategic planning document",
                tags=["strategy", "executive", "2025"],
                owner_id=admin.id
            ),
        ]
        
        db.add_all(docs)
        db.commit()
        
        # Create sample chunks for demo
        sample_content = {
            docs[0].id: [
                "Welcome to our company! This handbook outlines our policies and procedures.",
                "Working hours are flexible, with core hours from 10am to 4pm.",
                "All employees are entitled to 20 days of paid vacation per year.",
                "Health insurance is provided to all full-time employees.",
            ],
            docs[1].id: [
                "Remote work is available to all employees with manager approval.",
                "Employees must maintain a secure home office environment.",
                "VPN connection is required for accessing company resources remotely.",
                "Weekly team meetings are mandatory, either in person or via video.",
            ],
            docs[2].id: [
                "All systems must comply with SOC 2 Type II requirements.",
                "Data encryption is required for all sensitive information.",
                "Access to production systems requires multi-factor authentication.",
                "Security incidents must be reported within 24 hours.",
            ],
            docs[3].id: [
                "Q1 focus: Expand AI capabilities across all product lines.",
                "Target: 40% revenue growth through enterprise partnerships.",
                "Key initiative: Launch Enterprise AI Security Copilot by Q2.",
                "Budget allocation: $5M for AI R&D investments.",
            ],
        }
        
        for doc_id, contents in sample_content.items():
            for idx, content in enumerate(contents):
                chunk = DocumentChunk(
                    document_id=doc_id,
                    content=content,
                    chunk_index=idx
                )
                db.add(chunk)
        
        db.commit()
        print(f"  - Created {len(docs)} documents with sample content")
        
        # Create sample workflow requests
        print("\nCreating sample workflow requests...")
        
        requests = [
            WorkflowRequest(
                title="Access to HR Documents",
                description="I need access to the employee onboarding materials for training new team members.",
                request_type=RequestType.ACCESS_REQUEST.value,
                status=RequestStatus.PENDING.value,
                requester_id=employee.id
            ),
            WorkflowRequest(
                title="Security Audit Compliance Check",
                description="Urgent: Need compliance review before quarterly audit next week.",
                request_type=RequestType.COMPLIANCE_CHECK.value,
                status=RequestStatus.IN_REVIEW.value,
                ai_urgency="high",
                risk_score=65,
                requester_id=it_user.id
            ),
        ]
        
        db.add_all(requests)
        db.commit()
        
        print(f"  - Created {len(requests)} workflow requests")
        
        print("\n✓ Sample data created successfully!")
        print("\nYou can now:")
        print("  1. Run the server: uvicorn app.main:app --reload")
        print("  2. Open API docs: http://localhost:8000/docs")
        print("  3. Login with any of the sample users")
        
    except Exception as e:
        print(f"Error creating sample data: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    create_sample_data()
