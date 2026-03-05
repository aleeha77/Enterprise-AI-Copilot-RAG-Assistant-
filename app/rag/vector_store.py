"""
Vector Store for RAG
Lightweight FAISS-like implementation with fallback to pure Python
"""
import json
import pickle
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import math

from app.config import settings
from app.rag.embeddings import EmbeddingService


@dataclass
class VectorEntry:
    """Single vector entry in the store"""
    id: str
    vector: List[float]
    metadata: Dict


class VectorStore:
    """
    Vector storage and similarity search
    
    Supports:
    - FAISS (if installed)
    - Pure Python fallback (no dependencies)
    """
    
    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        """
        Initialize vector store
        
        Args:
            embedding_service: Optional embedding service for encoding
        """
        self.embedding_service = embedding_service or EmbeddingService()
        self.store_path = Path(settings.VECTOR_STORE_PATH)
        self.store_path.mkdir(parents=True, exist_ok=True)
        
        # In-memory storage
        self.vectors: List[VectorEntry] = []
        self.id_to_index: Dict[str, int] = {}
        
        # Try to use FAISS
        self._use_faiss = False
        self._faiss_index = None
        self._init_faiss()
        
        # Load existing data
        self._load_store()
    
    def _init_faiss(self):
        """Try to initialize FAISS"""
        try:
            import faiss
            self._use_faiss = True
            self._faiss_index = faiss.IndexFlatIP(settings.EMBEDDING_DIMENSION)
            print("Using FAISS for vector search")
        except ImportError:
            self._use_faiss = False
            print("FAISS not available, using pure Python vector search")
    
    def add_vector(
        self, 
        vector_id: str, 
        vector: List[float], 
        metadata: Optional[Dict] = None
    ) -> None:
        """
        Add a vector to the store
        
        Args:
            vector_id: Unique identifier
            vector: Embedding vector
            metadata: Optional metadata dict
        """
        if vector_id in self.id_to_index:
            # Update existing
            idx = self.id_to_index[vector_id]
            self.vectors[idx] = VectorEntry(
                id=vector_id,
                vector=vector,
                metadata=metadata or {}
            )
        else:
            # Add new
            self.vectors.append(VectorEntry(
                id=vector_id,
                vector=vector,
                metadata=metadata or {}
            ))
            self.id_to_index[vector_id] = len(self.vectors) - 1
        
        # Update FAISS if available
        if self._use_faiss:
            self._rebuild_faiss_index()
    
    def add_vectors_batch(
        self, 
        vector_ids: List[str], 
        vectors: List[List[float]], 
        metadatas: Optional[List[Dict]] = None
    ) -> None:
        """
        Add multiple vectors efficiently
        
        Args:
            vector_ids: List of unique identifiers
            vectors: List of embedding vectors
            metadatas: Optional list of metadata dicts
        """
        metadatas = metadatas or [{} for _ in vectors]
        
        for vid, vec, meta in zip(vector_ids, vectors, metadatas):
            self.vectors.append(VectorEntry(id=vid, vector=vec, metadata=meta))
            self.id_to_index[vid] = len(self.vectors) - 1
        
        if self._use_faiss:
            self._rebuild_faiss_index()
    
    def _rebuild_faiss_index(self):
        """Rebuild FAISS index from current vectors"""
        if not self._use_faiss:
            return
        
        import faiss
        import numpy as np
        
        if not self.vectors:
            self._faiss_index = faiss.IndexFlatIP(settings.EMBEDDING_DIMENSION)
            return
        
        vectors_np = np.array([v.vector for v in self.vectors], dtype=np.float32)
        
        # Normalize for cosine similarity
        faiss.normalize_L2(vectors_np)
        
        self._faiss_index = faiss.IndexFlatIP(settings.EMBEDDING_DIMENSION)
        self._faiss_index.add(vectors_np)
    
    def search(
        self, 
        query_vector: List[float], 
        top_k: int = 5,
        filter_metadata: Optional[Dict] = None
    ) -> List[Tuple[str, float, Dict]]:
        """
        Search for similar vectors
        
        Args:
            query_vector: Query embedding
            top_k: Number of results to return
            filter_metadata: Optional metadata filter
            
        Returns:
            List of (vector_id, score, metadata) tuples
        """
        if not self.vectors:
            return []
        
        if self._use_faiss and not filter_metadata:
            return self._faiss_search(query_vector, top_k)
        else:
            return self._python_search(query_vector, top_k, filter_metadata)
    
    def _faiss_search(
        self, 
        query_vector: List[float], 
        top_k: int
    ) -> List[Tuple[str, float, Dict]]:
        """Search using FAISS"""
        import numpy as np
        
        query_np = np.array([query_vector], dtype=np.float32)
        
        # Normalize
        import faiss
        faiss.normalize_L2(query_np)
        
        # Search
        k = min(top_k, len(self.vectors))
        scores, indices = self._faiss_index.search(query_np, k)
        
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0:
                entry = self.vectors[idx]
                results.append((entry.id, float(score), entry.metadata))
        
        return results
    
    def _python_search(
        self, 
        query_vector: List[float], 
        top_k: int,
        filter_metadata: Optional[Dict] = None
    ) -> List[Tuple[str, float, Dict]]:
        """Pure Python similarity search"""
        
        def cosine_sim(v1: List[float], v2: List[float]) -> float:
            dot = sum(a * b for a, b in zip(v1, v2))
            norm1 = math.sqrt(sum(a * a for a in v1))
            norm2 = math.sqrt(sum(b * b for b in v2))
            if norm1 == 0 or norm2 == 0:
                return 0.0
            return dot / (norm1 * norm2)
        
        # Calculate similarities
        results = []
        for entry in self.vectors:
            # Apply metadata filter if provided
            if filter_metadata:
                match = all(
                    entry.metadata.get(k) == v 
                    for k, v in filter_metadata.items()
                )
                if not match:
                    continue
            
            score = cosine_sim(query_vector, entry.vector)
            results.append((entry.id, score, entry.metadata))
        
        # Sort by score descending
        results.sort(key=lambda x: x[1], reverse=True)
        
        return results[:top_k]
    
    def search_text(
        self, 
        query_text: str, 
        top_k: int = 5,
        filter_metadata: Optional[Dict] = None
    ) -> List[Tuple[str, float, Dict]]:
        """
        Search using text query (embeds automatically)
        
        Args:
            query_text: Text query
            top_k: Number of results
            filter_metadata: Optional metadata filter
            
        Returns:
            List of (vector_id, score, metadata) tuples
        """
        query_vector = self.embedding_service.embed_text(query_text)
        return self.search(query_vector, top_k, filter_metadata)
    
    def delete_vector(self, vector_id: str) -> bool:
        """Delete a vector by ID"""
        if vector_id not in self.id_to_index:
            return False
        
        idx = self.id_to_index[vector_id]
        del self.vectors[idx]
        
        # Rebuild index mapping
        self.id_to_index = {v.id: i for i, v in enumerate(self.vectors)}
        
        if self._use_faiss:
            self._rebuild_faiss_index()
        
        return True
    
    def save_store(self) -> None:
        """Persist vector store to disk"""
        store_file = self.store_path / "vectors.pkl"
        
        with open(store_file, 'wb') as f:
            pickle.dump({
                'vectors': self.vectors,
                'id_to_index': self.id_to_index
            }, f)
        
        # Also save metadata as JSON for inspection
        metadata_file = self.store_path / "metadata.json"
        metadata = [
            {"id": v.id, "metadata": v.metadata}
            for v in self.vectors
        ]
        with open(metadata_file, 'w') as f:
            json.dump(metadata, f, indent=2)
    
    def _load_store(self) -> None:
        """Load vector store from disk"""
        store_file = self.store_path / "vectors.pkl"
        
        if store_file.exists():
            try:
                with open(store_file, 'rb') as f:
                    data = pickle.load(f)
                    self.vectors = data['vectors']
                    self.id_to_index = data['id_to_index']
                
                if self._use_faiss:
                    self._rebuild_faiss_index()
                    
                print(f"Loaded {len(self.vectors)} vectors from store")
            except Exception as e:
                print(f"Error loading vector store: {e}")
    
    def get_stats(self) -> Dict:
        """Get store statistics"""
        return {
            "total_vectors": len(self.vectors),
            "using_faiss": self._use_faiss,
            "dimension": settings.EMBEDDING_DIMENSION,
            "store_path": str(self.store_path)
        }
    
    def clear(self) -> None:
        """Clear all vectors"""
        self.vectors = []
        self.id_to_index = {}
        
        if self._use_faiss:
            self._rebuild_faiss_index()
