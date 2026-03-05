"""
Document Loading and Processing
Handles PDF, TXT, DOCX, and Markdown files
"""
import os
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import hashlib

from app.config import settings


@dataclass
class DocumentChunkData:
    """Represents a chunk of document text"""
    content: str
    chunk_index: int
    page_number: Optional[int] = None
    section: Optional[str] = None
    metadata: Optional[Dict] = None


class DocumentLoader:
    """
    Document loading and chunking service
    Supports PDF, TXT, DOCX, and Markdown
    """
    
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        """
        Initialize document loader
        
        Args:
            chunk_size: Maximum characters per chunk
            chunk_overlap: Overlap between chunks for context
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def load_file(self, file_path: str) -> str:
        """
        Load document content from file
        
        Args:
            file_path: Path to the document
            
        Returns:
            Extracted text content
        """
        path = Path(file_path)
        extension = path.suffix.lower()
        
        if extension == ".txt":
            return self._load_txt(file_path)
        elif extension == ".md":
            return self._load_markdown(file_path)
        elif extension == ".pdf":
            return self._load_pdf(file_path)
        elif extension == ".docx":
            return self._load_docx(file_path)
        else:
            raise ValueError(f"Unsupported file type: {extension}")
    
    def _load_txt(self, file_path: str) -> str:
        """Load plain text file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    
    def _load_markdown(self, file_path: str) -> str:
        """Load markdown file (strip formatting)"""
        content = self._load_txt(file_path)
        # Basic markdown cleanup
        content = re.sub(r'#+\s*', '', content)  # Remove headers
        content = re.sub(r'\*\*|\*|__|_', '', content)  # Remove bold/italic
        content = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', content)  # Clean links
        return content
    
    def _load_pdf(self, file_path: str) -> str:
        """
        Load PDF file using pypdf (pure Python, no compilation needed)
        """
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            text = ""
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n\n"
            return text
        except ImportError:
            # Fallback: Return placeholder with file info
            return f"[PDF Content from {file_path} - Install pypdf for extraction]"
        except Exception as e:
            return f"[Error reading PDF: {str(e)}]"
    
    def _load_docx(self, file_path: str) -> str:
        """Load DOCX file"""
        try:
            from docx import Document
            doc = Document(file_path)
            text = "\n".join([para.text for para in doc.paragraphs])
            return text
        except ImportError:
            return f"[DOCX Content from {file_path} - Install python-docx for extraction]"
    
    def chunk_text(self, text: str, metadata: Optional[Dict] = None) -> List[DocumentChunkData]:
        """
        Split text into overlapping chunks
        
        Args:
            text: Full document text
            metadata: Optional metadata to attach to chunks
            
        Returns:
            List of DocumentChunkData objects
        """
        # Clean text
        text = self._clean_text(text)
        
        if len(text) <= self.chunk_size:
            return [DocumentChunkData(
                content=text,
                chunk_index=0,
                metadata=metadata
            )]
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(text):
            end = start + self.chunk_size
            
            # Try to break at sentence boundary
            if end < len(text):
                # Look for sentence end
                sentence_end = text.rfind('.', start + self.chunk_size // 2, end)
                if sentence_end != -1:
                    end = sentence_end + 1
            
            chunk_text = text[start:end].strip()
            
            if chunk_text:
                chunks.append(DocumentChunkData(
                    content=chunk_text,
                    chunk_index=chunk_index,
                    section=self._detect_section(chunk_text),
                    metadata=metadata
                ))
                chunk_index += 1
            
            start = end - self.chunk_overlap
            if start < 0:
                start = end
        
        return chunks
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove control characters
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', text)
        return text.strip()
    
    def _detect_section(self, text: str) -> Optional[str]:
        """Detect section heading from chunk content"""
        # Look for common section patterns
        patterns = [
            r'^#+\s*(.+)',  # Markdown headers
            r'^(\d+\.?\s+[A-Z][a-z]+.{0,50})',  # Numbered sections
            r'^([A-Z][A-Z\s]+)(?:\n|:)',  # ALL CAPS headers
        ]
        
        for pattern in patterns:
            match = re.match(pattern, text[:200])
            if match:
                return match.group(1)[:100]
        
        return None
    
    def process_document(self, file_path: str) -> Tuple[str, List[DocumentChunkData]]:
        """
        Full document processing pipeline
        
        Returns:
            Tuple of (full_text, list_of_chunks)
        """
        # Load content
        content = self.load_file(file_path)
        
        # Create metadata
        metadata = {
            "source": file_path,
            "filename": Path(file_path).name,
            "hash": hashlib.md5(content.encode()).hexdigest()
        }
        
        # Chunk
        chunks = self.chunk_text(content, metadata)
        
        return content, chunks
    
    @staticmethod
    def get_file_info(file_path: str) -> Dict:
        """Get file metadata"""
        path = Path(file_path)
        return {
            "filename": path.name,
            "extension": path.suffix,
            "size_bytes": path.stat().st_size if path.exists() else 0,
            "exists": path.exists()
        }
