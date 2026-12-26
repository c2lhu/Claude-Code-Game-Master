"""
RAG-based Document Extraction Module

This module provides semantic/embedding-based extraction using local vectorization.
It's designed to be siloed and modular - can be excluded without affecting core functionality.

Install dependencies: pip install -e ".[rag]" or uv pip install -e ".[rag]"
"""

from importlib import import_module
from importlib.util import find_spec

# Look the dependencies up without importing them: sentence-transformers pulls in
# torch (~5s), and every `rag.<submodule>` import runs this file, including the
# keyword-only coarse index on each move.
_MISSING_DEPS = [
    name for name, module in (
        ("sentence-transformers", "sentence_transformers"),
        ("chromadb", "chromadb"),
    ) if find_spec(module) is None
]

# Only mark available if all deps present
RAG_AVAILABLE = len(_MISSING_DEPS) == 0


def check_rag_available() -> bool:
    """Check if RAG dependencies are installed."""
    return RAG_AVAILABLE


def get_missing_deps() -> list:
    """Get list of missing dependencies."""
    return _MISSING_DEPS.copy()


def require_rag():
    """Raise an error if RAG deps are not available."""
    if not RAG_AVAILABLE:
        missing = ", ".join(_MISSING_DEPS)
        raise ImportError(
            f"RAG dependencies not installed: {missing}\n"
            f"Install with: pip install -e '.[rag]' or uv pip install -e '.[rag]'"
        )


# Exports resolve on first use, and only exist when the deps do.
_EXPORTS = {
    'LocalEmbedder': 'embedder',
    'CampaignVectorStore': 'vector_store',
    'SemanticChunker': 'semantic_chunker',
    'RAGExtractor': 'rag_extractor',
    'EXTRACTION_QUERIES': 'extraction_queries',
    'get_queries_for_type': 'extraction_queries',
    'QuoteExtractor': 'quote_extractor',
}

__all__ = [
    'RAG_AVAILABLE',
    'check_rag_available',
    'get_missing_deps',
    'require_rag',
] + (list(_EXPORTS) if RAG_AVAILABLE else [])


def __getattr__(name):
    if RAG_AVAILABLE and name in _EXPORTS:
        return getattr(import_module(f"lib.rag.{_EXPORTS[name]}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
