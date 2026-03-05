"""
Chat API routes
RAG-based internal knowledge chatbot
"""
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db
from app.models.user import User
from app.auth.jwt_handler import get_current_user
from app.rag.chat import RAGChatbot

router = APIRouter(prefix="/chat", tags=["Chat"])

# Initialize chatbot
rag_chatbot = RAGChatbot()


# Pydantic schemas
class ChatMessage(BaseModel):
    """Chat message input"""
    message: str = Field(..., min_length=1, max_length=1000)
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "What is the policy for remote work?"
            }
        }


class SourceDocument(BaseModel):
    """Source document reference"""
    document_id: int
    document_title: str
    chunk_content: str
    relevance_score: float
    classification: str


class ChatResponseSchema(BaseModel):
    """Chat response with sources"""
    answer: str
    sources: List[SourceDocument]
    confidence: float
    processing_time_ms: float
    user_role: str
    accessible_classifications: List[str]


class ConversationMessage(BaseModel):
    """Single message in conversation"""
    role: str  # "user" or "assistant"
    content: str
    timestamp: datetime
    sources: Optional[List[SourceDocument]] = None


# In-memory conversation storage (use Redis in production)
conversations = {}


@router.post("/query", response_model=ChatResponseSchema)
async def chat_query(
    message: ChatMessage,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Query the internal knowledge base
    
    - Retrieves relevant documents based on user's access level
    - Generates response using RAG
    - Returns sources for transparency
    """
    # Get response
    response = rag_chatbot.chat(
        query=message.message,
        user=current_user,
        db=db,
        top_k=5
    )
    
    # Convert sources to response format
    sources = [
        SourceDocument(
            document_id=ctx.document_id,
            document_title=ctx.document_title,
            chunk_content=ctx.content[:200] + "..." if len(ctx.content) > 200 else ctx.content,
            relevance_score=round(ctx.relevance_score, 3),
            classification=ctx.classification
        )
        for ctx in response.sources
    ]
    
    # Determine accessible classifications
    from app.models.user import UserRole
    if current_user.role == UserRole.ADMIN.value:
        accessible = ["public", "internal", "confidential", "restricted"]
    elif current_user.role == UserRole.IT.value:
        accessible = ["public", "internal", "confidential"]
    else:
        accessible = ["public", "internal"]
    
    return ChatResponseSchema(
        answer=response.answer,
        sources=sources,
        confidence=response.confidence,
        processing_time_ms=response.processing_time_ms,
        user_role=current_user.role,
        accessible_classifications=accessible
    )


@router.post("/conversation/{conversation_id}/message", response_model=ChatResponseSchema)
async def add_to_conversation(
    conversation_id: str,
    message: ChatMessage,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Continue a conversation (maintains context)
    """
    # Initialize conversation if needed
    if conversation_id not in conversations:
        conversations[conversation_id] = {
            "user_id": current_user.id,
            "messages": [],
            "created_at": datetime.utcnow()
        }
    
    # Verify ownership
    if conversations[conversation_id]["user_id"] != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to this conversation")
    
    # Store user message
    conversations[conversation_id]["messages"].append(
        ConversationMessage(
            role="user",
            content=message.message,
            timestamp=datetime.utcnow()
        )
    )
    
    # Build context from conversation history
    history = conversations[conversation_id]["messages"]
    context_parts = [f"{m.role}: {m.content}" for m in history[-6:]]  # Last 6 messages
    enhanced_query = f"Previous conversation:\n{chr(10).join(context_parts)}\n\nCurrent question: {message.message}"
    
    # Get response
    response = rag_chatbot.chat(
        query=enhanced_query,
        user=current_user,
        db=db,
        top_k=5
    )
    
    # Store assistant response
    sources = [
        SourceDocument(
            document_id=ctx.document_id,
            document_title=ctx.document_title,
            chunk_content=ctx.content[:200] + "..." if len(ctx.content) > 200 else ctx.content,
            relevance_score=round(ctx.relevance_score, 3),
            classification=ctx.classification
        )
        for ctx in response.sources
    ]
    
    conversations[conversation_id]["messages"].append(
        ConversationMessage(
            role="assistant",
            content=response.answer,
            timestamp=datetime.utcnow(),
            sources=sources
        )
    )
    
    # Determine accessible classifications
    from app.models.user import UserRole
    if current_user.role == UserRole.ADMIN.value:
        accessible = ["public", "internal", "confidential", "restricted"]
    elif current_user.role == UserRole.IT.value:
        accessible = ["public", "internal", "confidential"]
    else:
        accessible = ["public", "internal"]
    
    return ChatResponseSchema(
        answer=response.answer,
        sources=sources,
        confidence=response.confidence,
        processing_time_ms=response.processing_time_ms,
        user_role=current_user.role,
        accessible_classifications=accessible
    )


@router.get("/conversation/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get conversation history"""
    if conversation_id not in conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    conv = conversations[conversation_id]
    
    if conv["user_id"] != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    return {
        "conversation_id": conversation_id,
        "message_count": len(conv["messages"]),
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "timestamp": m.timestamp.isoformat(),
                "has_sources": m.sources is not None
            }
            for m in conv["messages"]
        ],
        "created_at": conv["created_at"].isoformat()
    }


@router.delete("/conversation/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user)
):
    """Delete a conversation"""
    if conversation_id not in conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    if conversations[conversation_id]["user_id"] != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    del conversations[conversation_id]
    
    return {"message": "Conversation deleted"}


@router.get("/health")
async def chat_health():
    """Check chatbot health status"""
    return {
        "status": "healthy",
        "llm_mode": rag_chatbot.llm_mode,
        "vector_store_stats": rag_chatbot.vector_store.get_stats(),
        "timestamp": datetime.utcnow().isoformat()
    }
