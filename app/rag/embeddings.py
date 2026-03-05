"""
Embedding Service
Generates vector embeddings for text chunks
Supports mock mode for development without heavy dependencies
"""
from typing import List, Optional, Union
import hashlib
import math
from app.config import settings


class EmbeddingService:
    """
    Text embedding service with multiple backend support
    
    Modes:
    - mock: Generates deterministic pseudo-embeddings (no external deps)
    - sentence_transformers: Uses sentence-transformers library
    - openai: Uses OpenAI embeddings API
    """
    
    def __init__(self, mode: Optional[str] = None):
        """
        Initialize embedding service
        
        Args:
            mode: Embedding mode (mock, sentence_transformers, openai)
        """
        self.mode = mode or settings.LLM_MODE
        self.dimension = settings.EMBEDDING_DIMENSION
        self._model = None
        
        if self.mode == "sentence_transformers":
            self._init_sentence_transformers()
        elif self.mode == "openai":
            self._init_openai()
    
    def _init_sentence_transformers(self):
        """Initialize sentence transformers model"""
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer('all-MiniLM-L6-v2')
            self.dimension = self._model.get_sentence_embedding_dimension()
        except ImportError:
            print("Warning: sentence-transformers not installed, falling back to mock mode")
            self.mode = "mock"
    
    def _init_openai(self):
        """Initialize OpenAI embeddings"""
        try:
            import openai
            openai.api_key = settings.OPENAI_API_KEY
            self.dimension = 1536  # OpenAI embedding dimension
        except ImportError:
            print("Warning: openai not installed, falling back to mock mode")
            self.mode = "mock"
    
    def embed_text(self, text: str) -> List[float]:
        """
        Generate embedding for a single text
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats representing the embedding vector
        """
        if self.mode == "mock":
            return self._mock_embedding(text)
        elif self.mode == "sentence_transformers":
            return self._st_embedding(text)
        elif self.mode == "openai":
            return self._openai_embedding(text)
        else:
            return self._mock_embedding(text)
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding vectors
        """
        if self.mode == "mock":
            return [self._mock_embedding(t) for t in texts]
        elif self.mode == "sentence_transformers":
            return self._st_batch_embedding(texts)
        elif self.mode == "openai":
            return [self._openai_embedding(t) for t in texts]
        else:
            return [self._mock_embedding(t) for t in texts]
    
    def _mock_embedding(self, text: str) -> List[float]:
        """
        Generate a deterministic mock embedding
        
        This creates consistent embeddings based on text content,
        allowing semantic similarity to work at a basic level.
        """
        # Use hash for deterministic output
        text_hash = hashlib.sha256(text.lower().encode()).hexdigest()
        
        # Convert hash to numbers
        embedding = []
        for i in range(0, min(len(text_hash), self.dimension * 2), 2):
            # Convert hex pairs to normalized floats
            val = int(text_hash[i:i+2], 16) / 255.0 - 0.5
            embedding.append(val)
        
        # Pad or truncate to dimension
        while len(embedding) < self.dimension:
            # Add word-based features
            words = text.lower().split()
            for word in words[:self.dimension - len(embedding)]:
                word_hash = hash(word) % 1000 / 1000.0 - 0.5
                embedding.append(word_hash)
        
        embedding = embedding[:self.dimension]
        
        # Normalize
        norm = math.sqrt(sum(x*x for x in embedding))
        if norm > 0:
            embedding = [x / norm for x in embedding]
        
        return embedding
    
    def _st_embedding(self, text: str) -> List[float]:
        """Generate embedding using sentence transformers"""
        return self._model.encode(text).tolist()
    
    def _st_batch_embedding(self, texts: List[str]) -> List[List[float]]:
        """Batch embedding with sentence transformers"""
        embeddings = self._model.encode(texts)
        return [e.tolist() for e in embeddings]
    
    def _openai_embedding(self, text: str) -> List[float]:
        """Generate embedding using OpenAI API"""
        import openai
        response = openai.Embedding.create(
            input=text,
            model="text-embedding-ada-002"
        )
        return response['data'][0]['embedding']
    
    def cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate cosine similarity between two vectors
        
        Args:
            vec1: First vector
            vec2: Second vector
            
        Returns:
            Similarity score between -1 and 1
        """
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    def find_most_similar(
        self, 
        query_embedding: List[float], 
        embeddings: List[List[float]], 
        top_k: int = 5
    ) -> List[tuple]:
        """
        Find most similar embeddings
        
        Args:
            query_embedding: Query vector
            embeddings: List of candidate vectors
            top_k: Number of top results to return
            
        Returns:
            List of (index, similarity_score) tuples
        """
        similarities = [
            (i, self.cosine_similarity(query_embedding, emb))
            for i, emb in enumerate(embeddings)
        ]
        
        # Sort by similarity descending
        similarities.sort(key=lambda x: x[1], reverse=True)
        
        return similarities[:top_k]
