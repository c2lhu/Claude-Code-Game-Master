#!/usr/bin/env python3
"""
The default embedding model run in plain numpy.

Importing sentence-transformers (torch, transformers) takes several seconds, and every
tool call is a new process: one search phrase cost ~7 s of loading for ~5 ms of work.
This reads the same cached weights and does the same arithmetic, so its vectors are
interchangeable with the ones already stored. It covers exactly what all-MiniLM-L6-v2
is (BERT encoder, mean pooling, normalized) and refuses anything else; the caller then
uses sentence-transformers.
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

REPO = "sentence-transformers/"


class Unsupported(Exception):
    """Not cached yet, or not a model this code can run."""


def _cached(model: str, name: str) -> Path:
    from huggingface_hub import try_to_load_from_cache
    path = try_to_load_from_cache(model if "/" in model else REPO + model, name)
    if not isinstance(path, str):
        raise Unsupported(f"{name} of {model} is not in the local cache")
    return Path(path)


def _gelu(x):
    """x * Phi(x), with erf from Abramowitz & Stegun 7.1.26 (error below 2e-7)."""
    z = np.abs(x) * np.float32(0.7071067811865476)
    t = 1 / (1 + np.float32(0.3275911) * z)
    poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))))
    erf = np.sign(x) * (1 - poly * np.exp(-z * z))
    return (x * 0.5 * (1 + erf)).astype(np.float32)


def _softmax(x):
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


class LightBert:
    def __init__(self, model: str):
        config: Dict[str, Any] = json.loads(_cached(model, "config.json").read_text())
        pooling = json.loads(_cached(model, "1_Pooling/config.json").read_text())
        modules = [m["type"].rsplit(".", 1)[-1] for m in json.loads(_cached(model, "modules.json").read_text())]
        known = (config.get("model_type") == "bert" and config.get("hidden_act") == "gelu"
                 and config.get("position_embedding_type", "absolute") == "absolute"
                 and [k for k, v in pooling.items() if k.startswith("pooling_mode") and v is True]
                 == ["pooling_mode_mean_tokens"] and modules == ["Transformer", "Pooling", "Normalize"])
        if not known:
            raise Unsupported(f"{model} is not a mean-pooled BERT")
        limits = json.loads(_cached(model, "sentence_bert_config.json").read_text())

        from safetensors.numpy import load_file
        from tokenizers import Tokenizer
        self.w = load_file(str(_cached(model, "model.safetensors")))
        self.layers = config["num_hidden_layers"]
        self.heads = config["num_attention_heads"]
        self.eps = config["layer_norm_eps"]
        self.tokenizer = Tokenizer.from_file(str(_cached(model, "tokenizer.json")))
        self.tokenizer.no_padding()
        self.tokenizer.enable_truncation(limits["max_seq_length"])

    def _dense(self, x, name):
        return x @ self.w[name + ".weight"].T + self.w[name + ".bias"]

    def _norm(self, x, name):
        centred = x - x.mean(axis=-1, keepdims=True)
        spread = np.sqrt((centred * centred).mean(axis=-1, keepdims=True) + self.eps)
        return centred / spread * self.w[name + ".weight"] + self.w[name + ".bias"]

    def embed(self, text: str) -> np.ndarray:
        # sentence-transformers strips the text before tokenizing
        ids = self.tokenizer.encode(str(text).strip()).ids
        w, n = self.w, len(ids)
        x = (w["embeddings.word_embeddings.weight"][ids] + w["embeddings.position_embeddings.weight"][:n]
             + w["embeddings.token_type_embeddings.weight"][0])
        x = self._norm(x, "embeddings.LayerNorm")
        split = lambda m: m.reshape(n, self.heads, -1).transpose(1, 0, 2)
        for i in range(self.layers):
            at = f"encoder.layer.{i}."
            q, k, v = (split(self._dense(x, f"{at}attention.self.{part}")) for part in ("query", "key", "value"))
            seen = _softmax(q @ k.transpose(0, 2, 1) / np.sqrt(np.float32(q.shape[-1]))) @ v
            seen = self._dense(seen.transpose(1, 0, 2).reshape(n, -1), at + "attention.output.dense")
            x = self._norm(x + seen, at + "attention.output.LayerNorm")
            inner = self._dense(_gelu(self._dense(x, at + "intermediate.dense")), at + "output.dense")
            x = self._norm(x + inner, at + "output.LayerNorm")
        mean = x.mean(axis=0)
        return (mean / max(float(np.linalg.norm(mean)), 1e-12)).astype(np.float32)


def load(model: str) -> Optional[LightBert]:
    """The light model, or None when sentence-transformers has to do it."""
    try:
        return LightBert(model)
    except Exception:
        return None
