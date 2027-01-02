from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
import io
import logging
import os
from random import SystemRandom
import sqlite3
import sys
import time

from PySide6.QtCore import (QAbstractListModel, QByteArray, QBuffer, QIODevice, QMimeData,
                            QModelIndex, QObject, Qt, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QDrag, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog

import library as lib
import qqfolders
import recycle

LOG = logging.getLogger("interface")
WINDOWS_PNG = 'application/x-qt-windows-mime;value="PNG"'


def url(path):
    return QUrl.fromLocalFile(str(path)).toString()


def size_info(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(round(n / 1024),1)} KB"


def display(r, why=""):
    deadline = ((r["removed_at"] + recycle.HOUR_NS + 999_999) // 1_000_000
                if r["removed"] and r["removed_at"] is not None else 0)
    return dict(key=r["id"], thumb=url(lib.preview(r)), note=r["note"], tags=r["tags"],
                motion=url(lib.original(r)) if r["animated"] and not r["removed"] else "",
                caption=r["caption"] or "", star=bool(r["star"]), animated=bool(r["animated"]),
                preview=bool(r["is_preview"]), reason=why, removed=bool(r["removed"]),
                expiresAt=float(deadline))


class Cards(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.rows = []

    def roleNames(self):
        return {int(Qt.ItemDataRole.UserRole + 1): QByteArray(b"card")}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role):
        if role == Qt.ItemDataRole.UserRole + 1 and index.isValid() and 0 <= index.row() < len(self.rows):
            return self.rows[index.row()]

    def update(self, rows, *, same_view=True):
        if not same_view:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()
            return
        # Keep the grid's slots and viewport, even if a capped search fills the
        # deleted slot with result 61 or a background refresh coalesces changes.
        previous, current = len(self.rows), len(rows)
        overlap = min(previous, current)
        first = next((i for i in range(overlap) if self.rows[i] != rows[i]), overlap)
        if first < overlap:
            last = overlap - 1
            while last > first and self.rows[last] == rows[last]:
                last -= 1
            self.rows[first:last+1] = rows[first:last+1]
            self.dataChanged.emit(self.index(first), self.index(last))
        if current < previous:
            self.beginRemoveRows(QModelIndex(), current, previous - 1)
            del self.rows[current:]
            self.endRemoveRows()
        elif current > previous:
            self.beginInsertRows(QModelIndex(), previous, current - 1)
            self.rows.extend(rows[previous:])
            self.endInsertRows()


def search(params, ref):
    query, mode, section, tag, order = params
    with closing(lib.connect()) as db:
        db.execute("BEGIN")
        stats = dict(db.execute("""SELECT count(*) AS total, coalesce(sum(star),0) AS stars,
                  count(CASE WHEN note='' THEN 1 END) AS blank, count(CASE WHEN used>0 THEN 1 END) AS recent,
                  sum(is_preview) AS previews, count(CASE WHEN model=? AND vector IS NOT NULL THEN 1 END) AS indexed,
                  count(CASE WHEN length(caption)>0 THEN 1 END) AS captions,
                  coalesce(sum(animated),0) AS animations FROM stickers WHERE removed=0""",
                  (lib.semantic.MODEL_ID,)).fetchone())
        restorable = "removed=1 AND (removed_at IS NULL OR removed_at>?)"
        cutoff = time.time_ns() - recycle.HOUR_NS
        stats["deleted"] = db.execute(f"SELECT count(*) FROM stickers WHERE {restorable}",
                                      (cutoff,)).fetchone()[0]
        stats["batch"] = recycle.latest_batch(db, cutoff) if section == "deleted" else {}
        tags = Counter(t for r in db.execute("SELECT tags FROM stickers WHERE removed=0 AND tags<>''")
                       for t in r[0].split())
        stats["tags"] = [dict(title=k, count=v) for k, v in tags.most_common()]
        where = dict(stars="removed=0 AND star=1", recent="removed=0 AND used>0",
                     blank="removed=0 AND note=''", deleted=restorable,
                     animated="removed=0 AND animated=1").get(section, "removed=0")
        sort = dict(uses="uses DESC, used DESC, id DESC", old="source_time ASC, id ASC",
                    added="id DESC").get(order, "source_time DESC, id DESC")
        if section == "recent":
            sort = "used DESC"
        elif section == "deleted":
            sort = "removed_at DESC, id DESC"
        cols = "id, digest, ext, name, note, tags, caption, star, animated, removed, removed_at, is_preview"
        if mode == "image" or (query and mode != "text"):
            cols += ", model, vector"
        if mode == "image":
            cols += ", feature"
        rows = db.execute(f"SELECT {cols} FROM stickers WHERE {where} ORDER BY {sort}",
                          (cutoff,) if section == "deleted" else ()).fetchall()
        db.commit()
        if tag:
            rows = [r for r in rows if tag in r["tags"].split()]
        ranked = lib.rank(rows, query if mode != "image" else "", mode, ref if mode == "image" else None)
        stats["visualReady"] = lib.semantic.available()
        stats["literal"] = sum(1 for _, why in ranked if why == "文字")
        stats["shown"] = len(ranked)
        return stats, [display(r, why) for r, why in ranked]


def _png_data(image):
    buf = QBuffer()
    if not buf.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buf, "PNG"):
        raise OSError("无法生成剪贴板 PNG")
    return buf.data()


def _image_mime(path):
    image = QImage(str(path))
    if image.isNull():
        frame = lib.picture(path)[0]
        image = QImage(frame.tobytes(), frame.width, frame.height,
                       QImage.Format.Format_RGBA8888).copy()

    # Offer the transparent PNG first. Windows applications use both names.
    mime = QMimeData()
    png = _png_data(image)
    if sys.platform == "win32":
        mime.setData(WINDOWS_PNG, png)
    mime.setData("image/png", png)

    # Qt drops alpha when writing CF_DIB. Composite first so hidden RGB values
    # cannot show through, including along antialiased edges.
    if sys.platform == "win32" and image.hasAlphaChannel():
        bitmap = QImage(image.size(), QImage.Format.Format_RGB32)
        bitmap.fill(Qt.GlobalColor.white)
        with QPainter(bitmap) as painter:
            painter.drawImage(0, 0, image)
        image = bitmap
    mime.setImageData(image)
    return mime


def unpack_clipboard():
    clip = QApplication.clipboard()
    mime = clip.mimeData()
    if not mime:
        return []
    paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile() and
             Path(u.toLocalFile()).is_file() and Path(u.toLocalFile()).suffix.lower() in lib.EXTS]
    if paths:
        return paths
    # Our own imageData() can be the opaque compatibility bitmap.
    if clip.ownsClipboard() and mime.hasFormat("image/png"):
        return [bytes(mime.data("image/png"))]
    if mime.hasImage():
        img = clip.image()
        if not img.isNull():
            return [bytes(_png_data(img))]
    return []


class Bridge(QObject):
    loaded = Signal("QVariantMap")
    notice = Signal(str)
    progress = Signal(str, int, int)
    partial = Signal()
    referenceReady = Signal(str)
    qqSources = Signal("QVariantList")
    trashed = Signal(int)
    trashExpired = Signal("QVariantList")
    _answers = Signal(int, object)
    _ref = Signal(int, object)
    _done = Signal(str)
    _cleaned = Signal(bool)

    def __init__(self, cards):
        super().__init__()
        self.cards = cards
        self.window = None
        self.db = lib.connect()
        self.query_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="search")
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="index")
        self.cleaner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recycle")
        self.stop = Event()
        self.busy = False
        self.args = ("", "all", "all", "", "latest")
        self._view = None
        self._sample = []
        self.revision = 0
        self.ref_id = 0
        self.ref = None
        self._answers.connect(self.set_results)
        self._ref.connect(self.show_ref)
        self._done.connect(self.finish)
        self.partial.connect(self.refresh)
        self._qq = []
        self._ticket = 0
        self._armed = None
        self._clear = None
        self._retrying = False
        self._cleaning = False
        self._cleaned.connect(self._after_cleanup)
        self._reindex = False
        self._trash_timer = QTimer(self)
        self._trash_timer.setSingleShot(True)
        self._trash_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._trash_timer.timeout.connect(self.checkTrash)

    def close(self):
        self._trash_timer.stop()
        self.stop.set()
        self.cleaner.shutdown(cancel_futures=True)
        self.worker.shutdown(cancel_futures=True)
        self.query_worker.shutdown(cancel_futures=True)
        self.db.close()

    @Slot()
    def start(self):
        self.checkTrash()
        self.refresh()
        self.begin([])

    @Slot(str, str, str, str, str)
    def filter(self, query, mode, section, tag, order):
        self.args = (query.strip(), mode, section, tag, order)
        self.refresh()

    @Slot()
    def refresh(self):
        if self.stop.is_set():
            return
        self.revision += 1
        self.query_worker.submit(self.run_search, self.revision, self.args, self.ref)

    def run_search(self, version, params, ref):
        if version != self.revision:
            return
        try:
            answer = search(params, ref)
            if version == self.revision:
                self._answers.emit(version, answer)
        except Exception:
            LOG.exception("搜索异常")
            self.notice.emit("搜索未完成，请检查输入或本地索引")

    @Slot(int, object)
    def set_results(self, version, result):
        if self.stop.is_set() or self.revision != version:
            return
        stats, rows = result
        view = (self.args, self.ref_id if self.args[1] == "image" else None)
        self.cards.update(rows, same_view=self._view == view)
        self._view = view
        self.loaded.emit(stats)

    @Slot(bool, result="QVariantList")
    def recommendations(self, redraw):
        # Sample from the full active library, independently of the grid, sort
        # and search. Keep the same IDs when a favorite or a note changes.
        if redraw:
            keys = [r[0] for r in self.db.execute("SELECT id FROM stickers WHERE removed=0")]
            self._sample = SystemRandom().sample(keys, min(6, len(keys)))
        if not self._sample:
            return []
        marks = ",".join("?" for _ in self._sample)
        rows = self.db.execute(f"""SELECT id,digest,ext,note,tags,caption,star,animated,is_preview,
                                   removed,removed_at FROM stickers
                                   WHERE removed=0 AND id IN ({marks})""", self._sample)
        by_id = {r["id"]: display(r) for r in rows}
        return [by_id[key] for key in self._sample if key in by_id]

    def row(self, key):
        r = self.db.execute("SELECT * FROM stickers WHERE id=?", (key,)).fetchone()
        return r if r and not recycle.expired(r) else None

    @Slot(int, result="QVariantMap")
    def details(self, key):
        r = self.row(key)
        if not r:
            return {}
        v = display(r)
        v.update(image=url(lib.original(r)), info=f"{r['ext'].upper()}    {r['width']} × {r['height']}    {size_info(r['bytes'])}",
                 uses=r["uses"])
        return v

    @Slot(int, int, result=int)
    def neighbor(self, key, step):
        rows = self.cards.rows
        for i, r in enumerate(rows):
            if r["key"] == key and 0 <= i + step < len(rows):
                return rows[i + step]["key"]
        return 0

    @Slot(int, str, str)
    def save(self, key, note, tags):
        note = note.strip()[:1000]
        tags = lib.clean_tags(tags)
        with self.db:
            self.db.execute("UPDATE stickers SET note=?, tags=? WHERE id=?", (note, tags, key))
        self.refresh()

    @Slot(int)
    def star(self, key):
        with self.db:
            self.db.execute("UPDATE stickers SET star=1-star WHERE id=?", (key,))
        self.refresh()

    def _schedule_trash(self):
        if self._cleaning or self.stop.is_set():
            return
        delay = recycle.delay_ms(self.db, retry=self._retrying)
        if delay is None:
            self._trash_timer.stop()
        else:
            self._trash_timer.start(delay)

    @Slot()
    def checkTrash(self):
        if self._cleaning or self.stop.is_set():
            return
        try:
            keys = recycle.due_keys(self.db)
            if keys:
                self._trash_timer.stop()
                self._cleaning = True
                self.trashExpired.emit(keys)
                self.refresh()
                # QML releases an AnimatedImage file on the next event loop turn.
                QTimer.singleShot(60, self, lambda: self._start_cleanup(keys))
                return
            self._retrying = False
            self._schedule_trash()
        except sqlite3.Error:
            LOG.exception("回收站读取异常")
            self._trash_timer.start(recycle.RETRY_MS)

    def _start_cleanup(self, keys):
        if not self.stop.is_set():
            self.cleaner.submit(self._purge, keys, self._retrying)

    def _purge(self, keys, retrying):
        try:
            with closing(lib.connect(timeout=.5)) as db:
                _, failed = recycle.purge(db, keys, quiet=retrying)
        except (sqlite3.Error, ValueError, OSError):
            LOG.exception("回收站清理异常")
            failed = True
        self._cleaned.emit(bool(failed))

    @Slot(bool)
    def _after_cleanup(self, failed):
        self._cleaning = False
        if self.stop.is_set():
            return
        if failed and not self._retrying:
            self.notice.emit("部分到期文件暂时无法清理，稍后会自动重试")
        self._retrying = failed
        self._schedule_trash()

    @Slot(int, result=int)
    def prepareRemoval(self, key):
        self._clear = None
        r = self.row(key)
        if not r or r["removed"]:
            self.refresh()
            return 0
        # Only a second click from the same button can redeem this ticket.
        self._ticket += 1
        self._armed = (self._ticket, key, r["digest"], time.monotonic() + 5)
        return self._ticket

    @Slot(result="QVariantMap")
    def prepareClear(self):
        self._clear = self._armed = None
        if self.busy:
            self.notice.emit("正在处理图片，请完成后再试")
            return {}
        try:
            with closing(lib.connect(timeout=.4)) as db:
                items = recycle.active_items(db)
        except sqlite3.Error:
            self.notice.emit("暂时无法读取图库，请稍后重试")
            return {}
        if not items:
            self.refresh()
            self.notice.emit("图库中没有可删除的表情")
            return {}
        self._ticket += 1
        self._clear = (self._ticket, items, time.monotonic() + 120)
        return dict(ticket=self._ticket, total=len(items), stars=sum(bool(r[2]) for r in items))

    @Slot(int)
    def cancelClear(self, ticket):
        if self._clear and self._clear[0] == ticket:
            self._clear = None

    @Slot(int, str, result=str)
    def clearLibrary(self, ticket, confirmation):
        pending, self._clear = self._clear, None
        if (self.busy or not pending or pending[0] != ticket
                or time.monotonic() >= pending[2] or confirmation != str(len(pending[1]))):
            self.notice.emit("未删除任何表情，请重新核对图库数量")
            return ""
        try:
            with closing(lib.connect(timeout=.4)) as db:
                batch = recycle.move_all(db, pending[1])
        except sqlite3.Error:
            LOG.exception("批量移入回收站未完成")
            self.notice.emit("无法写入图库，未删除任何表情")
            return ""
        if not batch:
            self.refresh()
            self.notice.emit("图库已变化，未删除任何表情，请重新确认")
            return ""
        self._armed = None
        self._sample = []
        self.ref_id += 1
        self.ref = None
        self._schedule_trash()
        self.refresh()
        return batch

    @Slot(str, result=int)
    def restoreBatch(self, batch):
        try:
            with closing(lib.connect(timeout=.4)) as db:
                count = recycle.restore_batch(db, batch)
        except sqlite3.Error:
            LOG.exception("批量恢复未完成")
            self.notice.emit("图库暂时不可写，请稍后重试")
            return 0
        self._schedule_trash()
        self.refresh()
        if not count:
            self.notice.emit("这批表情已恢复或已到期")
            return 0
        if self.busy:
            self._reindex = True
        else:
            self.begin([])
        return count

    @Slot(int, bool, result=bool)
    @Slot(int, bool, int, result=bool)
    def remove(self, key, remove, ticket=0):
        armed, self._armed = self._armed, None
        if remove and (not armed or armed[:2] != (ticket, key) or time.monotonic() >= armed[3]):
            self.notice.emit("确认已取消，请重新点击删除")
            return False
        try:
            # A different app may hold a write lock. Keep this UI action bounded.
            with closing(lib.connect(timeout=.4)) as db:
                changed = recycle.move(db, key, armed[2]) if remove else recycle.restore(db, key)
        except sqlite3.Error:
            LOG.exception("回收站操作未完成")
            self.notice.emit("图库暂时不可写，请稍后重试")
            return False
        self._schedule_trash()
        self.refresh()
        if not changed:
            self.notice.emit("表情已变化，请重新选择" if remove else "表情已到期或已被恢复")
            return False
        if remove:
            self.trashed.emit(key)
        else:
            r = self.row(key)
            if r and not lib.original(r).is_file():
                self.notice.emit("已恢复记录，原图文件缺失，请重新导入同一文件")
                return True
            self.notice.emit("已恢复到图库")
            if r and (r["vector"] is None or r["model"] != lib.semantic.MODEL_ID
                      or r["caption"] is None):
                if self.busy:
                    self._reindex = True
                else:
                    self.begin([])
        return True

    def record(self, key):
        with self.db:
            self.db.execute("UPDATE stickers SET uses=uses+1, used=? WHERE id=?", (time.time_ns(), key))
        self.refresh()

    @Slot(int, bool)
    def copy(self, key, as_file):
        try:
            row = self.row(key)
            path = lib.original(row)
            if not path.exists():
                raise FileNotFoundError
            send_file = as_file or row["animated"]
            if send_file:
                mime = QMimeData()
                mime.setUrls([QUrl.fromLocalFile(str(path))])
            else:
                mime = _image_mime(path)
            QApplication.clipboard().setMimeData(mime)
            self.record(key)
            kind = "动图文件" if row["animated"] else "文件" if as_file else "图片"
            self.notice.emit(f"已复制{kind}，切到 QQ 按 Ctrl + V 粘贴")
        except Exception:
            LOG.exception("复制失败")
            self.notice.emit("复制失败，请检查图库中的文件")

    @Slot(int)
    def drag(self, key):
        row = self.row(key)
        if not row or not lib.original(row).exists():
            self.notice.emit("原图文件不存在")
            return
        drag = QDrag(self.window)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(lib.original(row)))])
        drag.setMimeData(mime)
        pix = QPixmap(str(lib.preview(row))).scaled(88, 88, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(pix)
        drag.setHotSpot(pix.rect().center())
        if drag.exec(Qt.DropAction.CopyAction) == Qt.DropAction.CopyAction:
            self.record(key)
        drag.deleteLater()

    @Slot(int)
    def export(self, key):
        row = self.row(key)
        if not row:
            self.notice.emit("这张表情已不在图库中")
            return
        safe = "".join(c for c in row["note"] if c not in '<>:"/\\|?*' and ord(c) > 31)
        name = (safe.strip()[:45] or "表情_" + str(key)) + "." + row["ext"]
        path, _ = QFileDialog.getSaveFileName(None, "另存表情", str(Path.home() / "Pictures" / name),
                                             f"图片 (*.{row['ext']})")
        if path:
            try:
                dest = Path(path).resolve()
                if lib.ROOT in dest.parents:
                    self.notice.emit("请将表情导出到图库之外")
                    return
                dest.write_bytes(lib.original(row).read_bytes())
                self.notice.emit("已保存到 " + str(dest.parent))
            except Exception:
                self.notice.emit("保存失败，请检查目标文件夹")

    @Slot()
    def folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(lib.ROOT)))

    @Slot()
    def discover(self):
        try:
            self._qq = qqfolders.discover()
            self.qqSources.emit([{"label": s["label"], "count": s["count"]} for s in self._qq])
        except Exception:
            LOG.exception("QQ 目录扫描异常")
            self.notice.emit("未找到本地 QQ 表情，请手动选择文件夹")

    @Slot(int, bool)
    def syncQQ(self, i, previews):
        if not (0 <= i < len(self._qq)):
            return
        path = self._qq[i]["path"]
        paths = qqfolders.list_files(path)
        if previews:
            paths += qqfolders.list_previews(path)
        if paths:
            self.begin(paths)
        else:
            self.notice.emit("在该账号的目录中未找到本地图片")

    @Slot(int, bool)
    def recoverAnimations(self, key, manual):
        if self.busy:
            self.notice.emit("正在处理上一批图片，请稍后再试")
            return
        if key:
            row = self.row(key)
            if not row or row["removed"] or not row["is_preview"]:
                self.notice.emit("这张表情已不是待补全的预览图")
                return
        path = ""
        if manual:
            if not key:
                return
            path, _ = QFileDialog.getOpenFileName(None, "选择从 QQ 保存的原始动图", "",
                "图片 (*.gif *.jpg *.jpeg *.png *.apng *.webp *.avif *.dat);;所有文件 (*)")
            if not path:
                return
        self.begin([], recovery=(key, path))

    def recover(self, key, path):
        self.progress.emit("recover", 0, 0)
        with closing(lib.connect()) as db:
            targets = lib.preview_targets(db, key)
            if not targets:
                return "没有可按 QQ 文件编号补全的预览图"
            candidates = ({code: [path] for code in targets} if path else
                          qqfolders.animation_candidates(set(targets)))
            result = lib.recover_animations(db, targets, candidates, self.progress.emit, self.stop.is_set)
        count = len(result["restored"])
        if count:
            self.partial.emit()
            return "已补回动图原件" if key else f"已补回 {count} 张动图，其余表情保持原样"
        if key and result["still"]:
            return "匹配的原件只有一帧，已保留现有预览"
        if result["failed"]:
            return "部分原件读取失败或不完整，已保留现有预览"
        if result["skipped"] and key:
            return "原件已在图库中，或这张预览已变化"
        if path:
            return "所选文件与这张预览的 QQ 编号不符，未替换"
        return ("个人表情缓存中没有匹配的动图，可点「选择原件」" if key
                else "未找到可补全的动图，现有预览已保留")

    @Slot(str)
    def choose(self, kind):
        filt = "图片 (*.png *.gif *.jpg *.jpeg *.jfif *.webp *.bmp *.apng *.avif)"
        if kind == "folder":
            path = QFileDialog.getExistingDirectory(None, "选择要导入的文件夹（含子文件夹）")
            if path:
                self.begin([path])
        elif kind == "image":
            path, _ = QFileDialog.getOpenFileName(None, "选择一张图片找相似表情", "", filt)
            if path:
                self.image_search(path)
        else:
            paths, _ = QFileDialog.getOpenFileNames(None, "选择要导入的表情", "", filt)
            if paths:
                self.begin(paths)

    @Slot("QVariantList", bool)
    def drop(self, sources, similar):
        files = [QUrl(str(v)).toLocalFile() for v in sources]
        files = [f for f in files if f]
        if not files:
            self.notice.emit("请拖入本地图片")
        elif similar:
            self.image_search(files[0])
        else:
            self.begin(files)

    @Slot(bool, result=bool)
    def paste(self, similar):
        files = unpack_clipboard()
        if not files:
            if not similar:
                self.notice.emit("剪贴板中没有图片")
            return False
        if similar:
            self.image_search(files[0])
        else:
            self.begin(files)
        return True

    @Slot(int)
    def similar(self, key):
        row = self.row(key)
        if row:
            self.image_search(str(lib.original(row)))

    def image_search(self, source):
        self.ref_id += 1
        self.query_worker.submit(self.encode, source, self.ref_id)

    def encode(self, source, seq):
        try:
            frame = lib.picture(io.BytesIO(source) if isinstance(source, bytes) else source)[0]
            frame.thumbnail((1100, 1100))
            features = lib.image_query(frame)
            frame.thumbnail((100, 100))
            thumb = io.BytesIO()
            frame.save(thumb, format="PNG")
            import base64
            uri = "data:image/png;base64," + base64.b64encode(thumb.getvalue()).decode("ascii")
            self._ref.emit(seq, (features, uri))
        except Exception:
            LOG.exception("处理参考图片失败")
            self.notice.emit("无法识别参考图，请选择其他图片")

    @Slot(int, object)
    def show_ref(self, seq, result):
        if seq == self.ref_id:
            self.ref = result[0]
            self.referenceReady.emit(result[1])

    @Slot()
    def retry(self):
        self.begin([])

    def begin(self, sources, recovery=None):
        if self.busy:
            self.notice.emit("正在处理上一批图片，请稍后再试")
            return
        self._clear = None
        self.busy = True
        self.worker.submit(self.process, sources, recovery)

    def process(self, sources, recovery=None):
        last = 0.
        def update(phase, current, total):
            nonlocal last
            self.progress.emit(phase, current, total)
            if current > 0 and (current == total or time.monotonic() - last >= 3.):
                last = time.monotonic()
                self.partial.emit()
        msg = ""
        try:
            if recovery is not None:
                msg = self.recover(*recovery)
            elif sources:
                self.progress.emit("import", 0, 0)
                n = lib.import_all(sources, update, self.stop.is_set)
                msg = f"新增 {n['added']} 张，跳过 {n['duplicate']} 张已有表情"
                if n["hidden"]:
                    msg += f"，{n['hidden']} 张在回收站中"
                if n["failed"]:
                    msg += f"，{n['failed']} 张无法读取"
                self.notice.emit(msg)
            errors = lib.index_pending(update, self.stop.is_set)
            if recovery is not None:
                if errors:
                    msg += f"，{errors} 张图片索引未完成"
            elif errors:
                msg = f"{errors} 张图片未能完成索引"
            elif sources and n["added"] and lib.semantic.available():
                msg = f"已为 {n['added']} 张新表情建立索引"
            else:
                msg = ""
        except Exception:
            LOG.exception("索引异常")
            msg = "处理图片遇到问题，请检查可用空间和模型"
        self._done.emit(msg)

    @Slot(str)
    def finish(self, msg):
        if self.stop.is_set():
            return
        self.busy = False
        self.progress.emit("", 0, 0)
        if msg:
            self.notice.emit(msg)
        self.refresh()
        if self._reindex:
            self._reindex = False
            self.begin([])
