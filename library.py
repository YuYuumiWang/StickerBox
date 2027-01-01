"""Local sticker catalogue. Each worker owns its SQLite connection."""
from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from pathlib import Path
from threading import Lock
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

import ocr_local
import recycle
import semantic

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("STICKER_BOX_DIR", HERE / "图库")).resolve()
ORIG, PREV = ROOT / "原图", ROOT / "预览"
DB = ROOT / "stickers.sqlite3"
FORMATS = {"PNG": "png", "JPEG": "jpg", "BMP": "bmp", "WEBP": "webp",
           "GIF": "gif", "AVIF": "avif"}
EXTS = {"." + v for v in FORMATS.values()} | {".jpeg", ".jfif", ".apng", ".jpe"}
LOG = logging.getLogger("catalog")

def connect(timeout=15):
    db = sqlite3.connect(DB, timeout=timeout)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA synchronous=NORMAL")
    return db


def setup():
    ORIG.mkdir(exist_ok=True, parents=True)
    PREV.mkdir(exist_ok=True, parents=True)
    with closing(connect()) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS stickers (
                id INTEGER PRIMARY KEY AUTOINCREMENT, digest TEXT NOT NULL UNIQUE, ext TEXT NOT NULL,
                name TEXT NOT NULL, width INTEGER, height INTEGER, animated INTEGER, bytes INTEGER,
                imported INTEGER, source_time INTEGER, used INTEGER DEFAULT 0, uses INTEGER DEFAULT 0,
                note TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
                star INTEGER NOT NULL DEFAULT 0, removed INTEGER NOT NULL DEFAULT 0,
                caption TEXT, feature BLOB, vector BLOB, model TEXT
            );
            CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT);
        """)
        if "is_preview" not in {r["name"] for r in db.execute("PRAGMA table_info(stickers)")}:
            db.execute("ALTER TABLE stickers ADD COLUMN is_preview INTEGER DEFAULT 0")
        recycle.install(db)


def original(row):
    return ORIG / (row["digest"] + "." + row["ext"])


def preview(row):
    return PREV / (row["digest"] + ".webp")


def picture(source):
    with Image.open(source) as img:
        if img.format not in FORMATS or img.width * img.height > 40_000_000:
            raise ValueError("不支持此格式或图片过大")
        ext = FORMATS[img.format]
        anim = bool(getattr(img, "is_animated", False))
        frame = ImageOps.exif_transpose(img).convert("RGBA")
        return frame, ext, anim


def opaque(image):
    if image.mode == "RGB":
        return image
    rgba = image.convert("RGBA")
    rgb = Image.new("RGB", image.size, "white")
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    return rgb


def unit(a):
    a = a.astype(np.float32).reshape(-1)
    return a / max(1.e-7, float(np.linalg.norm(a)))


def visual(image):
    """Low-frequency color, spatial luminance and contour comparisons."""
    rgb = opaque(image)
    small = np.asarray(rgb.resize((8, 8), Image.Resampling.LANCZOS), dtype=np.float32)
    gray = np.asarray(rgb.convert("L").resize((16, 16), Image.Resampling.LANCZOS), dtype=np.float32)
    changes = np.concatenate((np.diff(gray, axis=0).ravel(), np.diff(gray, axis=1).ravel()))
    # Including distance to white helps distinguish solid light and dark backgrounds.
    rgb_dir = unit(np.stack((small, 255 - small)))
    return np.concatenate((0.60 * rgb_dir, 0.55 * unit(gray - gray.mean()), 0.58 * unit(changes)))


def replace_bytes(path, data):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def qq_id(name):
    key = Path(name).stem.lower()
    return key if re.fullmatch("[0-9a-f]{32}", key) else None


def preview_targets(db, key=0):
    """Return unambiguous, active QQ previews, not a list of unrelated cache files."""
    rows = db.execute("""SELECT id,name,digest FROM stickers
                      WHERE is_preview=1 AND removed=0 AND animated=0""")
    targets, ambiguous = {}, set()
    for row in rows:
        code = qq_id(row["name"])
        if not code:
            continue
        if code in targets:
            ambiguous.add(code)
        targets[code] = row
    return {code: r for code, r in targets.items()
            if code not in ambiguous and (not key or r["id"] == key)}


def _content_id(data):
    # QQ uses the original file's MD5 for the preview basename. It is a lookup
    # key only. The catalogue continues to identify stored bytes by SHA-256.
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _counterpart(db, code, is_preview):
    """Resolve an exact QQ basename, protecting any matching recycled record."""
    rows = db.execute("""SELECT id,digest,name,removed FROM stickers
                       WHERE is_preview<>? AND substr(name,1,32)=? COLLATE NOCASE
                       ORDER BY removed DESC""", (is_preview, code))
    matches = [r for r in rows if qq_id(r["name"]) == code]
    if len(matches) == 1 or (matches and matches[0]["removed"]):
        return matches[0]
    return None


def _check_animation(raw):
    """A decodable first frame alone does not mean the download is complete."""
    with Image.open(io.BytesIO(raw)) as image:
        for n in range(image.n_frames):
            image.seek(n)
            if image.width * image.height > 40_000_000:
                raise ValueError("动图画面过大")
            image.load()


def recover_animations(db, targets, candidates, progress=lambda *a: None, stop=lambda: False):
    """Try exact originals only. Missing, stale or unsuitable files cannot create new rows."""
    result = dict(checked=len(targets), restored=[], still=0, failed=0, skipped=0)
    for n, (code, row) in enumerate(targets.items(), 1):
        if stop():
            break
        bad = False
        for path in candidates.get(code, ()):
            if stop():
                return result
            try:
                state = add(db, path, expected_preview=row)
            except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
                bad = True
                continue
            if state == "mismatch":
                continue
            if state == "added":
                result["restored"].append(row["id"])
            elif state == "still":
                result["still"] += 1
            else:
                result["skipped"] += 1
            break
        else:
            result["failed"] += int(bad)
        if n == len(targets) or n % 32 == 0:
            progress("recover", n, len(targets))
    return result


def add(db, source, *, expected_preview=None):
    """Copy original bytes unmodified. The source is never opened for writing."""
    is_preview = False
    if isinstance(source, bytes):
        raw = source
        name = "剪贴板.png"
        stamp = int(time.time())
    else:
        f = Path(source)
        if expected_preview is not None and (f.is_symlink() or not f.is_file()):
            return "mismatch"
        info = f.stat()
        if not (0 < info.st_size <= 100 * 1024**2):
            raise ValueError("文件为空或超过 100 MB")
        raw, name, stamp = f.read_bytes(), f.name, int(info.st_mtime)
        is_preview = (f.parent.name.lower() == "thumb"
                      and f.parent.parent.name.lower() == "personal_emoji")
    upgrade = None
    code = None
    if expected_preview is not None:
        code = qq_id(expected_preview["name"])
        if not code or _content_id(raw) != code:
            return "mismatch"
        upgrade = expected_preview
        is_preview = False
    digest = hashlib.sha256(raw).hexdigest()
    old = db.execute("SELECT * FROM stickers WHERE digest=?", (digest,)).fetchone()
    if old and old["removed"]:
        return "hidden"
    if old and expected_preview is not None:
        return "duplicate"
    if old and original(old).exists() and preview(old).exists():
        if old["is_preview"] and not is_preview and _content_id(raw) == qq_id(old["name"]):
            with db:
                db.execute("UPDATE stickers SET is_preview=0 WHERE id=? AND removed=0", (old["id"],))
        return "duplicate"
    if not old and upgrade is None and qq_id(name):
        match = _counterpart(db, qq_id(name), is_preview)
        if match and match["removed"]:
            return "hidden"
        if match and is_preview:
            return "duplicate"
        upgrade = match
    frame, ext, anim = picture(io.BytesIO(raw))
    if expected_preview is not None and not anim:
        return "still"
    if anim and not old and not is_preview and (expected_preview is not None or not isinstance(source, bytes)):
        # A user may have saved the original under a different filename.
        # Never infer an animation upgrade from a matching filename alone.
        if expected_preview is None:
            code = _content_id(raw)
            upgrade = _counterpart(db, code, False)
            if upgrade and upgrade["removed"]:
                return "hidden"
        if upgrade:
            _check_animation(raw)
            name = Path(upgrade["name"]).stem + "." + ext
    data = {"digest": digest, "ext": ext}
    w, h = frame.size
    frame.thumbnail((420, 420), Image.Resampling.LANCZOS)
    stream = io.BytesIO()
    frame.save(stream, format="WEBP", quality=90, method=2)
    feature = visual(frame).tobytes()
    with db:
        # Decoding may have taken a while. A deletion meanwhile must not turn a
        # preview into a different, newly imported original in the recycle bin.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        if upgrade:
            current = db.execute("""SELECT name FROM stickers
                WHERE id=? AND digest=? AND removed=0 AND is_preview=1""",
                (upgrade["id"], upgrade["digest"])).fetchone()
            if not current or current["name"] != upgrade["name"]:
                return "hidden"
            if db.execute("SELECT 1 FROM stickers WHERE digest=?", (digest,)).fetchone():
                return "duplicate"
        elif old and not db.execute("SELECT 1 FROM stickers WHERE id=? AND digest=? AND removed=0",
                                    (old["id"], old["digest"])).fetchone():
            return "hidden"
        replace_bytes(original(data), raw)
        replace_bytes(preview(data), stream.getvalue())
        if upgrade:
            db.execute("""INSERT OR IGNORE INTO replaced_previews(sticker_id,digest,ext)
                       SELECT id,digest,ext FROM stickers WHERE id=? AND is_preview=1""",
                       (upgrade["id"],))
            # Preserve both ordering timestamps as well as user edits and usage.
            db.execute("""UPDATE stickers SET digest=?,ext=?,name=?,width=?,height=?,animated=?,
                bytes=?,feature=?,is_preview=0,caption=NULL,model=NULL,vector=NULL WHERE id=?""",
                (digest, ext, name, w, h, int(anim), len(raw), feature, upgrade["id"]))
        else:
            db.execute("""INSERT OR IGNORE INTO stickers
                       (digest,ext,name,width,height,animated,bytes,imported,source_time,feature,is_preview)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (digest, ext, name, w, h, int(anim), len(raw), time.time_ns(), stamp,
                        feature, is_preview))
    return "added" if not old else "duplicate"


def gather(paths):
    for p in paths:
        if isinstance(p, bytes):
            yield p
            continue
        f = Path(p)
        if f.is_dir():
            if f.resolve() == ROOT or ROOT in f.resolve().parents:
                continue
            for base, dirs, files in os.walk(f):
                dirs[:] = [d for d in dirs if (Path(base) / d).resolve() != ROOT
                           and not (Path(base) / d).is_junction()]
                for name in sorted(files):
                    fp = Path(base) / name
                    if fp.suffix.lower() in EXTS:
                        yield str(fp)
        elif f.is_file():
            yield str(f)


def import_all(sources, progress=lambda *a: None, stop=lambda: False):
    paths = list(gather(sources))
    paths.sort(key=lambda p: os.path.getmtime(p) if isinstance(p, str) and os.path.isfile(p) else time.time())
    counts = dict(added=0, duplicate=0, hidden=0, failed=0)
    last = 0.
    progress("import", 0, len(paths))
    with closing(connect()) as db:
        for i, p in enumerate(paths, 1):
            if stop():
                break
            try:
                counts[add(db, p)] += 1
            except Exception:
                LOG.exception("无法导入第 %d 张图片", i)
                counts["failed"] += 1
            if time.monotonic() - last >= .45 or i == len(paths):
                progress("import", i, len(paths))
                last = time.monotonic()
    return counts


@lru_cache(maxsize=1)
def model():
    return semantic.Encoder()


model_lock = Lock()


def index_pending(progress=lambda *a: None, stop=lambda: False):
    """Restartable, commit as we go. OCR and the visual index can fail independently."""
    ocr = ocr_local.available()
    visual_ready = semantic.available()
    with closing(connect()) as db:
        items = db.execute("""SELECT id,digest,ext,model,vector IS NULL AS needs_vector,caption IS NULL AS needs_text
             FROM stickers WHERE removed=0 AND
             ((? AND (vector IS NULL OR model IS NOT ?)) OR (caption IS NULL AND ?))
             ORDER BY id DESC""", (int(visual_ready), semantic.MODEL_ID, int(ocr))).fetchall()
        if not items:
            return 0
        last = 0.
        errors = 0
        progress("index", 0, len(items))
        for i, r in enumerate(items, 1):
            if stop():
                break
            try:
                frame = picture(original(r))[0]
                frame.thumbnail((1100, 1100), Image.Resampling.LANCZOS)
                vec = None
                if visual_ready and (r["needs_vector"] or r["model"] != semantic.MODEL_ID):
                    with model_lock:
                        vec = unit(model().encode_image(opaque(frame))).tobytes()
                text = ocr_local.recognize(frame) if ocr and r["needs_text"] else None
                with db:
                    db.execute("""UPDATE stickers SET vector=COALESCE(?,vector), model=COALESCE(?,model),
                               caption=COALESCE(?,caption) WHERE id=? AND digest=? AND removed=0""",
                               (vec, semantic.MODEL_ID if vec is not None else None, text, r["id"], r["digest"]))
            except Exception:
                if errors < 3:
                    LOG.exception("索引出错 id=%s", r["id"])
                errors += 1
                if errors >= 10 and errors == i:
                    raise RuntimeError("索引启动失败，请检查本地模型文件")
            if time.monotonic() - last >= .65 or i == len(items):
                progress("index", i, len(items))
                last = time.monotonic()
    return errors


def fold(s):
    return "".join(unicodedata.normalize("NFKC", s or "").casefold().split())


def clean_tags(s):
    return " ".join(dict.fromkeys(part[:32] for part in re.split(r"[\s,，#、；;]+", s) if part))[:300]


def text_score(row, query):
    cols = (row["note"], row["tags"], row["caption"], Path(row["name"]).stem)
    scores = (6, 5, 3, 1)
    fields = [fold(c) for c in cols]
    dense = fold(query)
    for rank, val in zip(scores, fields):
        if dense in val:
            return rank + (1 if dense == val else .25)
    if all(any(fold(term) in val for val in fields) for term in query.split()):
        return 2.
    return 0.


@lru_cache(maxsize=100)
def phrase(s):
    with model_lock:
        return unit(model().encode_text(s))


def image_query(frame):
    if not semantic.available():
        return None, visual(frame)
    with model_lock:
        v = unit(model().encode_image(opaque(frame)))
    return v, visual(frame)


def rank(rows, query="", mode="all", reference=None):
    """Return (row, match reason) pairs, keeping exact hits ahead of model guesses."""
    query = query.strip()
    if not query and reference is None:
        return [(r, "") for r in rows]
    literal = []
    if reference is None and mode != "visual":
        for row in rows:
            score = text_score(row, query)
            if score:
                literal.append((score, row))
        literal.sort(key=lambda t: t[0], reverse=True)
    result = [(r, "文字") for _, r in literal]
    if reference is None and (mode == "text" or not semantic.available()):
        return result
    used = {r["id"] for _, r in literal}
    candidates = [r for r in rows if r["id"] not in used and
                  (reference is not None or (r["vector"] and r["model"] == semantic.MODEL_ID))]
    if not candidates:
        return result
    if reference is not None:
        vector, feat = reference
        scores = []
        for r in candidates:
            layout = np.frombuffer(r["feature"], dtype=np.float32)
            sim = 1. - min(2., float(np.linalg.norm(layout - feat))) * .64
            if vector is not None and r["vector"] and r["model"] == semantic.MODEL_ID:
                sem = float(np.dot(vector, np.frombuffer(r["vector"], dtype=np.float32)))
                sim = max(.73 * sem + .27 * sim, sim * .97)
            scores.append(sim)
    else:
        text = phrase(query)
        vectors = np.frombuffer(b"".join(r["vector"] for r in candidates), dtype=np.float32)
        scores = np.einsum("ij,j->i", vectors.reshape(len(candidates), -1), text)
    order = np.argsort(-np.asarray(scores), kind="stable")[:60]
    return result + [(candidates[i], "相似" if reference is not None else "画面") for i in order]
