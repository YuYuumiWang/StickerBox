"""Offline Chinese-CLIP embeddings for short Chinese queries and sticker images."""

from __future__ import annotations

import os
from pathlib import Path
import threading
import unicodedata

import numpy as np
from PIL import Image, ImageOps


MODEL_ID = "cnclip-b16-xenova-f2690486-int8-v1"
_MODELS = Path(__file__).resolve().parent / "models"
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)


def available():
    """A source checkout can operate without the optional model bundle."""
    return all((_MODELS / name).is_file() for name in ("image.onnx", "text.onnx", "vocab.txt"))


def _tokens(text: str):
    # Chinese BERT splits Han characters and punctuation before WordPiece.
    buf = []
    for char in unicodedata.normalize("NFD", text.lower()):
        code = ord(char)
        category = unicodedata.category(char)
        space = char.isspace()
        if not space and (category.startswith("C") or category == "Mn" or code == 0xFFFD):
            continue
        single = (
            0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF
            or 0xF900 <= code <= 0xFAFF or 0x20000 <= code <= 0x2FA1F
            or category.startswith("P") or (char.isascii() and not char.isalnum())
        )
        if space or single:
            if buf:
                yield "".join(buf)
                buf.clear()
            if not space:
                yield char
        else:
            buf.append(char)
    if buf:
        yield "".join(buf)


def _wordpiece(word, vocab):
    if word in vocab:
        return [vocab[word]]
    if len(word) > 100:
        return [vocab["[UNK]"]]
    start = 0
    pieces = []
    while start < len(word):
        for end in range(len(word), start, -1):
            token = ("" if start == 0 else "##") + word[start:end]
            if token in vocab:
                pieces.append(vocab[token])
                start = end
                break
        else:
            return [vocab["[UNK]"]]
    return pieces


def _pixels(image: Image.Image) -> np.ndarray:
    image = ImageOps.exif_transpose(image)
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    else:
        image = image.convert("RGB")
    image = image.resize((224, 224), Image.Resampling.BICUBIC)
    rgb = np.asarray(image, dtype=np.float32) / np.float32(255.0)
    return np.ascontiguousarray(((rgb - _MEAN) / _STD).transpose(2, 0, 1)[None])


class Encoder:
    """Lazily load independent text and image towers. One instance can be shared."""

    def __init__(self):
        self._sessions = {}
        self._vocab = None
        self._lock = threading.Lock()

    def _embed(self, kind, feeds):
        with self._lock:
            if kind not in self._sessions:
                import onnxruntime as ort

                options = ort.SessionOptions()
                options.intra_op_num_threads = min(6 if kind == "image" else 3, os.cpu_count() or 2)
                options.add_session_config_entry("session.intra_op.allow_spinning", "0")
                self._sessions[kind] = ort.InferenceSession(
                    str(_MODELS / f"{kind}.onnx"), sess_options=options,
                    providers=["CPUExecutionProvider"],
                )
            session = self._sessions[kind]
        # ORT sessions support concurrent runs. Text queries can proceed while indexing.
        vec = session.run([kind + "_embeds"], feeds)[0][0]
        norm = np.linalg.norm(vec)
        if not np.isfinite(norm) or norm < 1e-8:
            raise ValueError("模型未能提取有效特征")
        return np.asarray(vec / norm, dtype=np.float32)

    def encode_image(self, image: Image.Image) -> np.ndarray:
        return self._embed("image", {"pixel_values": _pixels(image)})

    def encode_text(self, text: str) -> np.ndarray:
        with self._lock:
            if self._vocab is None:
                lines = (_MODELS / "vocab.txt").read_text(encoding="utf-8").split("\n")
                self._vocab = {token: i for i, token in enumerate(lines) if token}
            vocab = self._vocab
        pieces = []
        for word in _tokens(text):
            pieces.extend(_wordpiece(word, vocab))
            if len(pieces) >= 62:
                break
        if not pieces:
            raise ValueError("请输入图片描述")
        ids = np.array([[vocab["[CLS]"], *pieces[:62], vocab["[SEP]"]]], dtype=np.int64)
        return self._embed("text", {"input_ids": ids, "attention_mask": np.ones_like(ids)})
