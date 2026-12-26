"""The numpy embedder must give sentence-transformers' vectors, or step aside."""

import subprocess
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from lib.rag import light_bert
from lib.rag.embedder import LocalEmbedder

ROOT = Path(__file__).resolve().parent.parent


class _Heavy:
    """Stands in for the sentence-transformers model."""

    def encode(self, texts, **kw):
        return np.ones(3) if isinstance(texts, str) else np.ones((len(texts), 3))


def _with(monkeypatch, light):
    monkeypatch.setattr(light_bert, "load", lambda model: light)
    e = LocalEmbedder()
    monkeypatch.setattr(e, "_ensure_model", lambda: setattr(e, "_model", _Heavy()))
    return e


def test_falls_back_when_the_light_model_cannot_run(monkeypatch):
    e = _with(monkeypatch, None)
    assert e.embed("x").shape == (3,) and e.embed_batch(["x", "y"]).shape == (2, 3)


def test_big_batches_use_the_real_library(monkeypatch):
    class Light:
        def embed(self, text):
            return np.zeros(3)
    e = _with(monkeypatch, Light())
    assert not e.embed("x").any() and not e.embed_batch(["x"] * e.LIGHT_BATCH).any()
    assert e.embed_batch(["x"] * (e.LIGHT_BATCH + 1)).all()


def test_unknown_model_is_refused():
    assert light_bert.load("no-such-model-anywhere") is None


def test_same_vectors_as_sentence_transformers():
    light = light_bert.load(LocalEmbedder.DEFAULT_MODEL)
    if light is None:
        pytest.skip("the embedding model is not in the local cache")
    pytest.importorskip("sentence_transformers")
    texts = ["who sold him a lamp", "  Ποιος σκότωσε τον θεό; ", "", "naïve café — “quotes” 🎲", "long text. " * 400]
    e = LocalEmbedder()
    e._ensure_model()
    real = e._model.encode(texts, convert_to_numpy=True)
    assert np.abs(np.stack([light.embed(t) for t in texts]) - real).max() < 1e-5


def test_one_query_does_not_import_torch():
    if light_bert.load(LocalEmbedder.DEFAULT_MODEL) is None:
        pytest.skip("the embedding model is not in the local cache")
    code = ("import sys; from lib.rag.embedder import LocalEmbedder; "
            "LocalEmbedder().embed('hello'); print('torch' in sys.modules)")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.stdout.strip() == "False", r.stdout + r.stderr
