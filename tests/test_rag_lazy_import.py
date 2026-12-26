"""The rag package must not load torch just because a light submodule is used."""

import subprocess
import sys
from pathlib import Path

import pytest

import lib.rag as rag

ROOT = Path(__file__).resolve().parent.parent


def test_coarse_index_does_not_import_the_model_stack():
    code = ("import sys; from lib.rag.coarse_index import CoarseIndex; "
            "print([m for m in ('torch', 'sentence_transformers', 'chromadb') if m in sys.modules])")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.stdout.strip() == "[]", r.stdout + r.stderr


def test_exports_match_availability():
    assert rag.check_rag_available() == (not rag.get_missing_deps())
    if rag.RAG_AVAILABLE:
        from lib.rag import LocalEmbedder
        from lib.rag.embedder import LocalEmbedder as direct
        assert LocalEmbedder is direct
    else:
        assert "LocalEmbedder" not in rag.__all__
    with pytest.raises(AttributeError):
        rag.no_such_name
