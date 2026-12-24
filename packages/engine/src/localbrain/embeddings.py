"""Pluggable local embedding engine: ONNX (bge-small-en-v1.5) + Unix socket daemon + fast zero-dep hashed dense fallback."""

from __future__ import annotations

import array
import functools
import hashlib
import json
import math
import os
import re
import socket
from pathlib import Path
from typing import Protocol

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def pack_vector(vec: list[float] | array.array[float]) -> bytes:
    if isinstance(vec, array.array) and vec.typecode == "f":
        return vec.tobytes()
    arr = array.array("f", vec)
    return arr.tobytes()


def unpack_vector(blob: bytes) -> array.array[float]:
    arr = array.array("f")
    arr.frombytes(blob)
    return arr


def dot_similarity(a: list[float] | array.array[float], b: list[float] | array.array[float]) -> float:
    if len(a) != len(b):
        return 0.0
    return float(math.sumprod(a, b))


@functools.lru_cache(maxsize=16384)
def _feature_bucket_sign(feat: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest()
    bucket = int.from_bytes(digest[:2], "little") % dim
    sign = 1.0 if (digest[2] & 1) else -1.0
    return bucket, sign


class HashedDenseEmbedder:
    """Zero-dependency deterministic 256-dim L2-normalized semantic feature-hash embedder.

    Combines word unigrams, word bigrams, and character 3-grams so morphological variants
    and partial semantic overlaps retrieve cleanly even before downloading ONNX weights.
    """

    name = "hashed-256"
    dim = 256

    def embed(self, texts: list[str]) -> list[list[float]]:
        dim = self.dim
        bucket_sign = _feature_bucket_sign
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * dim
            tokens = TOKEN_RE.findall(text.lower())
            n_tokens = len(tokens)
            for idx, tok in enumerate(tokens):
                b, s = bucket_sign(f"w:{tok}", dim)
                vec[b] += s * 2.0
                tlen = len(tok)
                if tlen >= 4:
                    b, s = bucket_sign(f"p:{tok[:4]}", dim)
                    vec[b] += s * 1.2
                if tlen >= 3:
                    for i in range(tlen - 2):
                        b, s = bucket_sign(f"c:{tok[i : i + 3]}", dim)
                        vec[b] += s * 0.45
                if idx + 1 < n_tokens:
                    b, s = bucket_sign(f"b:{tok}_{tokens[idx + 1]}", dim)
                    vec[b] += s * 1.5

            norm = math.sqrt(math.sumprod(vec, vec))
            if norm > 0.0:
                inv = 1.0 / norm
                vec = [v * inv for v in vec]
            out.append(vec)
        return out


class OnnxEmbedder:
    """ONNX Runtime embedder for local bge-small-en-v1.5 (384-dim) quantized models."""

    name = "onnx-bge-small"
    dim = 384

    def __init__(self, model_dir: Path) -> None:
        import numpy as np  # type: ignore[import-not-found]
        import onnxruntime as ort  # type: ignore[import-not-found]
        from tokenizers import Tokenizer  # type: ignore[import-not-found]

        model_file = model_dir / "model_quantized.onnx"
        if not model_file.is_file():
            model_file = model_dir / "model.onnx"
        tok_file = model_dir / "tokenizer.json"
        if not model_file.is_file() or not tok_file.is_file():
            raise FileNotFoundError(f"ONNX model or tokenizer missing in {model_dir}")

        self._np = np
        self._tokenizer = Tokenizer.from_file(str(tok_file))
        self._tokenizer.enable_truncation(max_length=512)
        self._tokenizer.enable_padding(length=None)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        self._session = ort.InferenceSession(str(model_file), sess_options=opts, providers=["CPUExecutionProvider"])
        self._input_names = {i.name for i in self._session.get_inputs()}

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        np = self._np
        encs = self._tokenizer.encode_batch(texts)
        input_ids = np.array([e.ids for e in encs], dtype=np.int64)
        attention_mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feeds: dict[str, object] = {"input_ids": input_ids, "attention_mask": attention_mask}
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)
        outputs = self._session.run(None, feeds)
        hidden = outputs[0]
        cls_vecs = hidden[:, 0, :]
        norms = np.linalg.norm(cls_vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        normalized = cls_vecs / norms
        return normalized.astype(np.float32).tolist()


class SocketEmbedClient:
    """Thin client talking to a resident Unix-socket embedder daemon."""

    def __init__(self, socket_path: Path, timeout: float = 0.8) -> None:
        self.socket_path = socket_path
        self.timeout = timeout
        self.name = "socket-daemon"
        self.dim = 384

    def is_alive(self) -> bool:
        if not self.socket_path.exists():
            return False
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect(str(self.socket_path))
                sock.sendall(b'{"op":"ping"}\n')
                resp = json.loads(sock.recv(4096).decode("utf-8"))
                self.name = str(resp.get("backend", self.name))
                self.dim = int(resp.get("dim", self.dim))
                return bool(resp.get("ok"))
        except (OSError, ValueError, TypeError):
            return False

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({"op": "embed", "texts": texts}).encode("utf-8") + b"\n"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout * 4)
            sock.connect(str(self.socket_path))
            sock.sendall(payload)
            chunks: list[bytes] = []
            while True:
                data = sock.recv(65536)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
            resp = json.loads(b"".join(chunks).decode("utf-8"))
            return resp["vectors"]


def get_embedder(backend: str = "auto", onnx_model_dir: Path | None = None, socket_path: Path | None = None) -> Embedder | None:
    if backend == "none":
        return None
    if socket_path and backend in ("auto", "onnx"):
        client = SocketEmbedClient(socket_path)
        if client.is_alive():
            return client
    if backend in ("auto", "onnx") and onnx_model_dir and onnx_model_dir.is_dir():
        try:
            return OnnxEmbedder(onnx_model_dir)
        except Exception:
            if backend == "onnx":
                raise
    return HashedDenseEmbedder()


def serve_embed_daemon(socket_path: Path, backend: str = "auto", onnx_model_dir: Path | None = None) -> None:
    embedder = get_embedder(backend=backend, onnx_model_dir=onnx_model_dir, socket_path=None)
    if embedder is None:
        raise RuntimeError("Embedder disabled (backend=none)")
    socket_path.parent.mkdir(parents=True, exist_ok=True)
    if socket_path.exists():
        socket_path.unlink()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
        srv.bind(str(socket_path))
        os.chmod(socket_path, 0o600)
        srv.listen(16)
        while True:
            conn, _ = srv.accept()
            with conn:
                conn.settimeout(5.0)
                try:
                    raw = b""
                    while b"\n" not in raw and len(raw) < 4 * 1024 * 1024:
                        part = conn.recv(65536)
                        if not part:
                            break
                        raw += part
                    if not raw:
                        continue
                    try:
                        req = json.loads(raw.decode("utf-8"))
                        op = req.get("op") if isinstance(req, dict) else None
                        if op == "ping":
                            res = {"ok": True, "backend": embedder.name, "dim": embedder.dim}
                        elif op == "embed":
                            res = {"ok": True, "vectors": embedder.embed(list(req.get("texts", [])))}
                        else:
                            res = {"ok": False, "error": f"unknown op: {op}"}
                    except Exception as exc:
                        res = {"ok": False, "error": str(exc)}
                    conn.sendall(json.dumps(res).encode("utf-8") + b"\n")
                except OSError:
                    continue
