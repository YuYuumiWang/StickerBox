"""Check actual QML recovery and GIF playback without using QQ or the clipboard."""
from contextlib import closing
import hashlib
from io import BytesIO
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import traceback
import unittest
from unittest.mock import patch


class AnimationUiTests(unittest.TestCase):
    def test_animation_controls(self):
        run = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve())],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
        self.assertEqual(run.returncode, 0, run.stdout.decode("utf8", errors="replace"))


def exercise(qt, win, api):
    from PySide6.QtCore import QObject, Qt, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    grid = win.findChild(QQuickItem, "grid")
    viewer = win.findChild(QObject, "viewer")

    def items(node):
        yield node
        for child in node.childItems():
            yield from items(child)

    def find(name):
        return next((p for p in items(win.contentItem()) if p.objectName() == name and p.isVisible()), None)

    def wait(condition):
        end = time.monotonic() + 6
        while not condition():
            assert time.monotonic() < end, "UI timeout"
            QTest.qWait(24)
            time.sleep(.01)
        win.grabWindow()
        QTest.qWait(40)

    def click(p):
        if isinstance(p, str):
            widget = find(p)
            assert widget and widget.isEnabled(), p
            p = widget.mapToScene(QPointF(widget.width() / 2, widget.height() / 2)).toPoint()
        QTest.mouseMove(win, p)
        QTest.qWait(25)
        QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p)
        QTest.qWait(60)

    def doc():
        result = viewer.property("doc")
        return result.toVariant() if hasattr(result, "toVariant") else result

    def movie(name):
        wait(lambda: find(name) is not None and find(name).property("frameCount") > 1)
        widget = find(name)
        first = widget.property("currentFrame")
        wait(lambda: widget.property("currentFrame") != first)
        assert widget.property("playing")

    def tile(n):
        return grid.mapToScene(QPointF(grid.property("cellWidth") * (n + .5),
                                       grid.property("cellHeight") * .4)).toPoint()

    def restored():
        return not api.busy and doc().get("animated")

    try:
        win.resize(940, 620)
        wait(lambda: len(api.cards.rows) == 3 and not api.busy)
        click(tile(0))
        wait(lambda: doc().get("preview"))
        find("memo").setProperty("text", "尚未保存的备注")
        click("restoreAnimation")
        wait(restored)
        assert find("restoreAnimation") is None
        assert find("memo").property("text") == "尚未保存的备注"
        assert find("copyDetail").property("text") == "复制动图"
        movie("detailAnimation")
        key = doc()["key"]
        QTest.keyClick(win, Qt.Key.Key_Escape)
        wait(lambda: not viewer.property("visible"))
        assert api.row(key)["note"] == "尚未保存的备注"
        QTest.mouseMove(win, tile(0))
        movie("hoverAnimation")
        QTest.mouseMove(win, tile(1))
        wait(lambda: find("hoverAnimation") is None)
        click(tile(1))
        wait(lambda: doc().get("preview"))
        with patch("bridge.QFileDialog.getOpenFileName", return_value=(str(manual), "")):
            click("chooseAnimation")
        wait(restored)
        movie("detailAnimation")
        QTest.keyClick(win, Qt.Key.Key_Escape)
        wait(lambda: not viewer.property("visible"))
        click("qqImport")
        wait(lambda: find("restoreAnimationBatch") is not None)
        click("restoreAnimationBatch")
        wait(lambda: not api.busy and all(row["animated"] for row in api.cards.rows))
        assert len(api.cards.rows) == 3
    except BaseException:
        traceback.print_exc()
        qt.exit(1)
        return
    qt.exit(0)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix="sticker-animation-ui-") as tmp:
        folder = Path(tmp).resolve()
        root = folder / "sandbox"
        os.environ.update(STICKER_BOX_DIR=str(root), QT_QPA_PLATFORM="offscreen",
                          QT_QUICK_BACKEND="software",
                          QT_QPA_FONTDIR=str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
        logging.basicConfig(stream=sys.stderr, level=logging.ERROR)
        from PIL import Image
        import app
        import library
        import qqfolders

        assert library.ROOT == root and not library.DB.exists()
        cache = folder / "Tencent Files"
        manual = folder / "从 QQ 另存的图片.jpg"
        library.setup()
        with closing(library.connect()) as db, db:
            for n, color in enumerate(("red", "green", "blue")):
                raw = BytesIO()
                Image.new("RGB", (80, 80), color).save(raw, "GIF", save_all=True, duration=125, loop=0,
                    append_images=[Image.new("RGB", (80, 80), "white")])
                code = hashlib.md5(raw.getvalue(), usedforsecurity=False).hexdigest()
                thumb = cache / "1" / qqfolders._PERSONAL / "Thumb" / (code + ".png")
                original = cache / "2" / qqfolders._PERSONAL / "Ori" / (code + ".jpg")
                thumb.parent.mkdir(parents=True, exist_ok=True)
                original.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (30, 30), color).save(thumb)
                (manual if n == 1 else original).write_bytes(raw.getvalue())
                assert library.add(db, thumb) == "added"
            db.execute("UPDATE stickers SET caption='',source_time=id")
        with patch.object(qqfolders, "_roots", return_value=[cache]), \
             patch.object(library, "index_pending", return_value=0):
            sys.exit(app.run(exercise))
