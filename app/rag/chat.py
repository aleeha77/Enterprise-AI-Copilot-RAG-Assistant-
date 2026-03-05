"""
RAG Chatbot
Retrieval-Augmented Generation for internal knowledge Q&A
"""
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
from sqlalchemy.orm import Session

from app.rag.vector_store import VectorStore
from app.rag.embeddings import EmbeddingService
from app.models.document import Document, DocumentChunk
from app.models.user import User
from app.auth.rbac import check_document_access
from app.config import settings


@dataclass
class RetrievedContext:
    """Context retrieved for a query"""
    chunk_id: int
    document_id: int
    document_title: str
    content: str
    relevance_score: float
    classification: str


@dataclass
class ChatResponse:
    """Chat response with sources"""
    answer: str
    sources: List[RetrievedContext]
    confidence: float
    processing_time_ms: float


class RAGChatbot:
    """
    RAG-based internal chatbot
    - Retrieves relevant document chunks
    - Enforces access control
    - Generates responses (mock or real LLM)
    """
    
    def __init__(
        self, 
        vector_store: Optional[VectorStore] = None,
        embedding_service: Optional[EmbeddingService] = None
    ):
        """Initialize RAG chatbot"""
        self.embedding_service = embedding_service or EmbeddingService()
        self.vector_store = vector_store or VectorStore(self.embedding_service)
        self.llm_mode = settings.LLM_MODE
    
    def retrieve_context(
        self,
        query: str,
        user: User,
        db: Session,
        top_k: int = 5
    ) -> List[RetrievedContext]:
        """
        Retrieve relevant document chunks with access control
        
        Args:
            query: User's question
            user: Current user for access control
            db: Database session
            top_k: Number of chunks to retrieve
            
        Returns:
            List of accessible, relevant context chunks
        """
        contexts = []
        
        # First try vector store
        search_results = self.vector_store.search_text(query, top_k=top_k * 2)
        
        for vector_id, score, metadata in search_results:
            # Get chunk from database
            try:
                chunk_id = int(vector_id.replace("chunk_", ""))
            except:
                continue
            
            chunk = db.query(DocumentChunk).filter(DocumentChunk.id == chunk_id).first()
            if not chunk:
                continue
            
            # Get document for access check
            document = db.query(Document).filter(Document.id == chunk.document_id).first()
            if not document:
                continue
            
            # Check access control
            if not check_document_access(user, document):
                continue
            
            contexts.append(RetrievedContext(
                chunk_id=chunk.id,
                document_id=document.id,
                document_title=document.title,
                content=chunk.content,
                relevance_score=score,
                classification=document.classification
            ))
            
            if len(contexts) >= top_k:
                break
        
        # Fallback: Direct database search if vector store has no results
        if not contexts:
            contexts = self._database_search(query, user, db, top_k)
        
        return contexts
    
    def _database_search(
        self,
        query: str,
        user: User,
        db: Session,
        top_k: int = 5
    ) -> List[RetrievedContext]:
        """
        Fallback search directly in database using keyword matching
        Used when vector store is empty or has no results
        """
        contexts = []
        query_terms = query.lower().split()
        
        # Get all chunks with their documents
        chunks = db.query(DocumentChunk).join(Document).all()
        
        scored_chunks = []
        for chunk in chunks:
            document = db.query(Document).filter(Document.id == chunk.document_id).first()
            if not document:
                continue
            
            # Check access
            if not check_document_access(user, document):
                continue
            
            # Simple keyword scoring
            content_lower = chunk.content.lower()
            title_lower = document.title.lower()
            score = sum(
                2 if term in title_lower else 1 if term in content_lower else 0
                for term in query_terms
            )
            
            if score > 0:
                scored_chunks.append((chunk, document, score))
        
        # Sort by score descending
        scored_chunks.sort(key=lambda x: x[2], reverse=True)
        
        for chunk, document, score in scored_chunks[:top_k]:
            contexts.append(RetrievedContext(
                chunk_id=chunk.id,
                document_id=document.id,
                document_title=document.title,
                content=chunk.content,
                relevance_score=min(score / 10.0, 1.0),  # Normalize to 0-1
                classification=document.classification
            ))
        
        return contexts
    
    def generate_response(
        self,
        query: str,
        contexts: List[RetrievedContext]
    ) -> str:
        """
        Generate response using retrieved context
        
        Args:
            query: User's question
            contexts: Retrieved relevant chunks
            
        Returns:
            Generated answer
        """
        # Handle conversational messages first
        conversational_response = self._handle_conversation(query)
        if conversational_response:
            return conversational_response
        
        if not contexts:
            return "I couldn't find any relevant information in the documents you have access to. Try asking about:\n• Remote work policy\n• Security compliance\n• Vacation and benefits\n• Company handbook\n\nOr upload documents in the Documents tab to expand my knowledge!"
        
        if self.llm_mode == "mock":
            return self._mock_response(query, contexts)
        elif self.llm_mode == "openai":
            return self._openai_response(query, contexts)
        else:
            return self._mock_response(query, contexts)
    
    def _handle_conversation(self, query: str) -> str:
        """
        Handle conversational messages like greetings, help requests, etc.
        Returns None if message should be processed as a document query.
        """
        query_lower = query.lower().strip()
        
        # Greetings
        greetings = ['hi', 'hello', 'hey', 'howdy', 'greetings', 'good morning', 'good afternoon', 'good evening']
        if query_lower in greetings or any(query_lower.startswith(g + ' ') or query_lower.startswith(g + ',') for g in greetings):
            return """Hello! 👋 I'm your Enterprise AI Assistant. I can help you with:

• **Company Policies** - Ask about remote work, vacation, working hours
• **Security & Compliance** - SOC 2, data encryption, MFA requirements
• **HR Information** - Employee handbook, benefits, guidelines
• **Document Search** - Find information across uploaded documents

Try asking: "What's the remote work policy?" or "Tell me about security compliance"

You can also upload documents in the **Documents** tab to expand my knowledge base!"""

        # Thanks
        thanks = ['thanks', 'thank you', 'thx', 'tysm', 'ty']
        if query_lower in thanks or any(t in query_lower for t in thanks):
            return "You're welcome! 😊 Let me know if you have any other questions about company policies or documents."

        # Help
        help_words = ['help', 'what can you do', 'how do you work', 'what are you', 'who are you']
        if any(h in query_lower for h in help_words):
            return """I'm an AI-powered knowledge assistant for your organization! Here's what I can do:

**📚 Document Search**
Ask questions and I'll search through company documents to find relevant information.

**🔐 Access-Controlled**
I only show information you're authorized to access based on your role.

**📄 Example Questions:**
• "What is the remote work policy?"
• "How many vacation days do employees get?"
• "What are the security compliance requirements?"
• "Tell me about data encryption policies"

**💡 Tips:**
• Be specific in your questions for better results
• Upload documents in the Documents tab to expand my knowledge
• I show my sources so you can verify information"""

        # Goodbyes
        goodbyes = ['bye', 'goodbye', 'see you', 'later', 'cya']
        if query_lower in goodbyes or any(g in query_lower for g in goodbyes):
            return "Goodbye! Have a great day! Feel free to come back anytime you have questions. 👋"

        # Small talk - but encourage actual questions
        small_talk = ['how are you', "what's up", 'sup', 'wassup']
        if any(s in query_lower for s in small_talk):
            return "I'm doing great, thanks for asking! 🤖 I'm ready to help you find information in company documents. What would you like to know about?"

        # Not conversational - return None to process as document query
        return None
    
    def _mock_response(self, query: str, contexts: List[RetrievedContext]) -> str:
        """
        Generate mock response (no LLM required)
        Creates a well-structured response from retrieved content
        """
        # Extract key information from contexts
        response_parts = []
        
        response_parts.append(f"Based on the internal documentation I found, here's what I can tell you about your question:\n")
        
        # Group by document
        doc_contents = {}
        for ctx in contexts:
            if ctx.document_title not in doc_contents:
                doc_contents[ctx.document_title] = []
            doc_contents[ctx.document_title].append(ctx.content)
        
        # Build response
        for doc_title, contents in doc_contents.items():
            response_parts.append(f"\n**From {doc_title}:**")
            for content in contents[:2]:  # Limit per document
                # Extract most relevant sentences
                sentences = content.split('.')
                relevant = [s.strip() for s in sentences if len(s.strip()) > 20][:3]
                if relevant:
                    response_parts.append("• " + '. '.join(relevant) + ".")
        
        response_parts.append(f"\n\n*This answer is based on {len(contexts)} document section(s) from your accessible internal knowledge base.*")
        
        return '\n'.join(response_parts)
    
    def _openai_response(self, query: str, contexts: List[RetrievedContext]) -> str:
        """Generate response using OpenAI API"""
        try:
            import openai
            
            # Build context string
            context_text = "\n\n---\n\n".join([
                f"[{ctx.document_title}]: {ctx.content}"
                for ctx in contexts
            ])
            
            prompt = f"""You are an internal knowledge assistant for an enterprise organization. 
Answer the user's question based ONLY on the provided internal documents.
If the documents don't contain relevant information, say so clearly.
Always cite which document the information came from.

INTERNAL DOCUMENTS:
{context_text}

USER QUESTION: {query}

ANSWER:"""
            
            response = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a helpful internal knowledge assistant."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=500,
                temperature=0.3
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"Error generating response: {str(e)}. Falling back to context summary."
    
    def chat(
        self,
        query: str,
        user: User,
        db: Session,
        top_k: int = 5
    ) -> ChatResponse:
        """
        Full chat pipeline: retrieve, check access, generate
        
        Args:
            query: User's question
            user: Current user
            db: Database session
            top_k: Number of context chunks
            
        Returns:
            ChatResponse with answer and sources
        """
        import time
        start_time = time.time()
        
        # Retrieve relevant context
        contexts = self.retrieve_context(query, user, db, top_k)
        
        # Generate response
        answer = self.generate_response(query, contexts)
        
        # Calculate confidence based on relevance scores
        if contexts:
            avg_relevance = sum(c.relevance_score for c in contexts) / len(contexts)
            confidence = min(avg_relevance + 0.3, 1.0)  # Adjust and cap at 1.0
        else:
            confidence = 0.1
        
        processing_time = (time.time() - start_time) * 1000  # Convert to ms
        
        return ChatResponse(
            answer=answer,
            sources=contexts,
            confidence=round(confidence, 2),
            processing_time_ms=round(processing_time, 2)
        )
    
    def index_document(
        self,
        document: Document,
        chunks: List[DocumentChunk]
    ) -> int:
        """
        Index document chunks into vector store
        
        Args:
            document: Document model
            chunks: List of document chunks
            
        Returns:
            Number of chunks indexed
        """
        texts = [chunk.content for chunk in chunks]
        embeddings = self.embedding_service.embed_batch(texts)
        
        vector_ids = []
        metadatas = []
        
        for chunk, embedding in zip(chunks, embeddings):
            vector_id = f"chunk_{chunk.id}"
            vector_ids.append(vector_id)
            metadatas.append({
                "document_id": document.id,
                "document_title": document.title,
                "classification": document.classification,
                "chunk_index": chunk.chunk_index
            })
            
            # Update chunk with vector ID
            chunk.vector_id = vector_id
        
        self.vector_store.add_vectors_batch(vector_ids, embeddings, metadatas)
        self.vector_store.save_store()
        
        return len(chunks)
