"""One-hour local recycle bin. Only copies owned by this catalogue may be unlinked."""
from __future__ import annotations

from contextlib import closing
import hashlib
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
LOG = logging.getLogger("recycle")
HOUR_NS = 3600 * 1_000_000_000
RETRY_MS = 30_000


def install(db):
    columns = {r[1] for r in db.execute("PRAGMA table_info(stickers)")}
    if "removed_at" not in columns:
        db.execute("ALTER TABLE stickers ADD COLUMN removed_at INTEGER")
    if "removal_batch" not in columns:
        db.execute("ALTER TABLE stickers ADD COLUMN removal_batch TEXT")
    # Older versions did not record when (or with what consent) an item was
    # removed. Leave these entries recoverable until a new confirmed deletion.
    db.execute("""CREATE INDEX IF NOT EXISTS trash_dates ON stickers(removed_at)
                  WHERE removed=1""")
    # A QQ thumbnail can later be replaced by a full-size file under the same ID.
    db.execute("""CREATE TABLE IF NOT EXISTS replaced_previews (
                  sticker_id INTEGER NOT NULL, digest TEXT NOT NULL, ext TEXT NOT NULL,
                  PRIMARY KEY(sticker_id, digest))""")


def move(db, key, digest):
    """Mark only the exact item the user just confirmed, never extend its deadline."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        return db.execute("""UPDATE stickers SET removed=1, removed_at=?, removal_batch=NULL
                          WHERE id=? AND digest=? AND removed=0""",
                          (time.time_ns(), key, digest)).rowcount == 1


def restore(db, key):
    with db:
        db.execute("BEGIN IMMEDIATE")
        return db.execute("""UPDATE stickers SET removed=0, removed_at=NULL, removal_batch=NULL
                          WHERE id=? AND removed=1 AND (removed_at IS NULL OR removed_at>?)""",
                          (key, time.time_ns() - HOUR_NS)).rowcount == 1


def active_items(db):
    """Snapshot exactly which originals and favorites the user is confirming."""
    return tuple(tuple(r) for r in db.execute(
        "SELECT id,digest,star FROM stickers WHERE removed=0 ORDER BY id"))


def move_all(db, expected):
    """Move the whole confirmed set in one transaction, leaving earlier trash alone."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not expected or active_items(db) != expected:
            return ""
        batch = uuid.uuid4().hex
        count = db.execute("""UPDATE stickers SET removed=1, removed_at=?, removal_batch=?
                              WHERE removed=0""", (time.time_ns(), batch)).rowcount
        if count != len(expected):
            raise sqlite3.IntegrityError("批量删除未完整执行")
        return batch


def latest_batch(db, cutoff):
    row = db.execute("""SELECT removal_batch, count(*), max(removed_at) AS stamp
                        FROM stickers WHERE removed=1 AND removed_at>? AND removal_batch IS NOT NULL
                        GROUP BY removal_batch ORDER BY stamp DESC LIMIT 1""", (cutoff,)).fetchone()
    if not row:
        return {}
    return dict(token=row[0], count=row[1], expiresAt=(row[2] + HOUR_NS + 999_999) // 1_000_000)


def restore_batch(db, batch):
    """Restore only the remaining members of one unexpired bulk operation."""
    if not batch:
        return 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        return db.execute("""UPDATE stickers SET removed=0, removed_at=NULL, removal_batch=NULL
                             WHERE removed=1 AND removal_batch=? AND removed_at>?""",
                          (batch, time.time_ns() - HOUR_NS)).rowcount


def expired(row):
    return bool(row["removed"] and row["removed_at"] is not None
                and row["removed_at"] <= time.time_ns() - HOUR_NS)


def due_keys(db):
    return [r[0] for r in db.execute(
        "SELECT id FROM stickers WHERE removed=1 AND removed_at<=? ORDER BY removed_at",
        (time.time_ns() - HOUR_NS,))]


def delay_ms(db, *, retry=False):
    """Next real deadline. A locked file must not delay the next item's expiry."""
    now = time.time_ns()
    first = db.execute("SELECT min(removed_at) FROM stickers WHERE removed=1").fetchone()[0]
    if first is None:
        return None
    if first <= now - HOUR_NS and retry:
        future = db.execute("SELECT min(removed_at) FROM stickers WHERE removed=1 AND removed_at>?",
                            (now - HOUR_NS,)).fetchone()[0]
        if future is None:
            return RETRY_MS
        first = future
    return max(1, min(RETRY_MS, (first + HOUR_NS - now + 999_999) // 1_000_000))


def _targets(root, digest, ext):
    # Never construct an unlink target from the original import path or filename.
    if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
            or ext not in ("png", "jpg", "gif", "webp", "bmp", "avif")):
        raise ValueError("无效的图库文件标识")
    paths = (root / "原图" / f"{digest}.{ext}", root / "预览" / f"{digest}.webp")
    for p in paths:
        if p.resolve() != p or p.is_symlink() or p.parent.is_junction() or p.parent.is_symlink():
            raise ValueError("图库路径已重定向")
    return paths


def purge(db, keys, *, quiet=False):
    """Recheck under the write lock. If a file is busy, keep a durable retry record."""
    if not keys:
        return 0, 0
    db_path = Path(db.execute("PRAGMA database_list").fetchone()[2])
    if db_path.name != "stickers.sqlite3" or db_path.resolve() != db_path:
        raise ValueError("图库路径异常，已停止清理")
    done = failed = 0
    db.execute("PRAGMA main.secure_delete=ON")
    for key in keys:
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("""SELECT digest,ext FROM stickers
                                  WHERE id=? AND removed=1 AND removed_at<=?""",
                                 (key, time.time_ns() - HOUR_NS)).fetchone()
                if row is None:
                    continue
                paths = list(_targets(db_path.parent, row[0], row[1]))
                previous = db.execute("""SELECT p.digest,p.ext FROM replaced_previews p
                                      WHERE p.sticker_id=? AND NOT EXISTS (
                                          SELECT 1 FROM stickers s WHERE s.digest=p.digest)""", (key,))
                for old in previous:
                    paths.extend(_targets(db_path.parent, old[0], old[1]))
                # Do the SQL writes first. A failed unlink rolls back both deletes.
                db.execute("DELETE FROM replaced_previews WHERE sticker_id=?", (key,))
                db.execute("DELETE FROM stickers WHERE id=?", (key,))
                for path in paths:
                    path.unlink(missing_ok=True)
            done += 1
        except (OSError, ValueError, sqlite3.Error) as error:
            failed += 1
            if failed == 1 and not quiet:
                LOG.warning("回收站清理未完成，稍后重试 id=%s", key, exc_info=True)
            if isinstance(error, sqlite3.OperationalError):
                break
    if done:
        db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
    return done, failed


def instance_name(root):
    return "local-stickerbox-" + hashlib.sha256(str(root).encode()).hexdigest()[:20]


def finish_after_exit():
    """Continue an existing countdown without keeping Qt Quick or the ML model loaded."""
    subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                      "--finish-pending"], cwd=HERE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _wait_for_expiry():
    from PySide6.QtCore import QLockFile

    root = Path(os.environ.get("STICKER_BOX_DIR", HERE / "图库")).resolve()
    db_file = root / "stickers.sqlite3"
    name = instance_name(root)
    gui_lock = HERE / (name + ".lock")
    lock = QLockFile(str(HERE / (name + ".cleanup.lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(1500):
        return
    retrying = False
    try:
        # No startup task or permanent service. A new GUI takes over on launch.
        while db_file.is_file() and not gui_lock.exists():
            try:
                with closing(sqlite3.connect(db_file.as_uri() + "?mode=rw", uri=True, timeout=2)) as db:
                    _, failed = purge(db, due_keys(db), quiet=retrying)
                    retrying = bool(failed)
                    delay = delay_ms(db, retry=retrying)
                    if delay is None:
                        return
            except sqlite3.Error:
                if not retrying:
                    LOG.warning("等待图库锁，稍后重试", exc_info=True)
                retrying = True
                delay = RETRY_MS
            time.sleep(delay / 1000)
    finally:
        lock.unlock()


if __name__ == "__main__" and sys.argv[1:] == ["--finish-pending"]:
    logging.basicConfig(filename=HERE / "运行日志.txt", encoding="utf-8", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    _wait_for_expiry()
