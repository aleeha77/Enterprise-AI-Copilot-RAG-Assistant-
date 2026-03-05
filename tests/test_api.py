"""
Basic tests for Enterprise AI Security Copilot
Run with: pytest tests/test_api.py -v
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db


# Create test database
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_database():
    """Create tables before each test"""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


client = TestClient(app)


class TestHealth:
    """Test health endpoints"""
    
    def test_health_check(self):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
    
    def test_root(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "Enterprise AI Security Copilot" in response.json()["message"]


class TestAuth:
    """Test authentication endpoints"""
    
    def test_register_user(self):
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser",
                "password": "testpass123",
                "department": "Engineering"
            }
        )
        assert response.status_code == 201
        data = response.json()
        assert data["username"] == "testuser"
        assert data["role"] == "employee"
    
    def test_register_duplicate_email(self):
        # First registration
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser1",
                "password": "testpass123"
            }
        )
        # Duplicate email
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",
                "username": "testuser2",
                "password": "testpass123"
            }
        )
        assert response.status_code == 400
    
    def test_login_success(self):
        # Register first
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "login@example.com",
                "username": "loginuser",
                "password": "testpass123"
            }
        )
        # Login
        response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "loginuser",
                "password": "testpass123"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
    
    def test_login_invalid_credentials(self):
        response = client.post(
            "/api/v1/auth/login",
            data={
                "username": "nonexistent",
                "password": "wrongpass"
            }
        )
        assert response.status_code == 401


class TestChat:
    """Test chat endpoints"""
    
    def get_auth_header(self):
        """Helper to get auth header"""
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "chat@example.com",
                "username": "chatuser",
                "password": "testpass123"
            }
        )
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "chatuser", "password": "testpass123"}
        )
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}
    
    def test_chat_query(self):
        headers = self.get_auth_header()
        response = client.post(
            "/api/v1/chat/query",
            json={"message": "What is the company policy?"},
            headers=headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "answer" in data
        assert "sources" in data
        assert "confidence" in data
    
    def test_chat_health(self):
        response = client.get("/api/v1/chat/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"


class TestWorkflows:
    """Test workflow endpoints"""
    
    def get_auth_header(self):
        """Helper to get auth header"""
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "workflow@example.com",
                "username": "workflowuser",
                "password": "testpass123"
            }
        )
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "workflowuser", "password": "testpass123"}
        )
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}
    
    def test_create_workflow_request(self):
        headers = self.get_auth_header()
        response = client.post(
            "/api/v1/workflows/requests",
            json={
                "title": "Test Access Request",
                "description": "I need access to the test documents for the project.",
                "request_type": "access_request"
            },
            headers=headers
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Test Access Request"
        assert data["ai_urgency"] is not None  # AI classified
        assert data["risk_score"] >= 0
    
    def test_list_workflow_requests(self):
        headers = self.get_auth_header()
        # Create a request first
        client.post(
            "/api/v1/workflows/requests",
            json={
                "title": "Another Request",
                "description": "Description for the request that should be processed."
            },
            headers=headers
        )
        # List requests
        response = client.get(
            "/api/v1/workflows/requests",
            headers=headers
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
