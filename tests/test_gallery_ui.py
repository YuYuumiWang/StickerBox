"""Exercise real gallery controls in an offscreen process, using only generated images."""
from contextlib import closing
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


class GalleryUiTests(unittest.TestCase):
    def test_gallery(self):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve())],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout.decode("utf8", errors="replace"))


def exercise(qt, win, api):
    import numpy as np
    from PySide6.QtCore import QObject, Qt, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    from random import SystemRandom

    grid = win.findChild(QQuickItem, "grid")
    sheet = win.findChild(QObject, "recommendations")
    viewer = win.findChild(QObject, "viewer")

    def nodes(item):
        yield item
        for child in item.childItems():
            yield from nodes(child)

    def find(name):
        choices = [i for i in nodes(win.contentItem()) if i.objectName() == name and i.isVisible()]
        assert choices, name
        return choices[0]

    def event(ms=24):
        QTest.qWait(ms)
        win.grabWindow()
        time.sleep(.01)

    def wait(condition):
        deadline = time.monotonic() + 5
        while not condition():
            assert time.monotonic() < deadline, "UI timeout"
            event()
        event(50)

    def click(target, button=Qt.MouseButton.LeftButton):
        if isinstance(target, QQuickItem):
            target = target.mapToScene(QPointF(target.width() / 2, target.height() / 2)).toPoint()
        QTest.mouseMove(win, target)
        event()
        QTest.mouseClick(win, button, Qt.KeyboardModifier.NoModifier, target)
        event(40)

    def prop(obj, key):
        value = obj.property(key)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def batch():
        return [row["key"] for row in prop(sheet, "batch")]

    def offset():
        return grid.property("contentY") - grid.property("originY")

    def delete_from(name, capped):
        point = grid.mapToScene(QPointF(grid.property("cellWidth") * .5,
                                        grid.property("cellHeight") * 1.26)).toPoint()
        count = len(api.cards.rows)
        before = offset()
        if name == "trashTile":
            QTest.mouseMove(win, point)
            event(80)
        else:
            click(point, Qt.MouseButton.RightButton if name == "trashMenu" else Qt.MouseButton.LeftButton)
        button = find(name)
        key = button.property("stickerKey")
        click(button)
        assert button.property("armed") and len(api.cards.rows) == count
        click(button)
        wait(lambda: all(row["key"] != key for row in api.cards.rows))
        assert offset() == before and before > 0, (name, before, offset())
        assert len(api.cards.rows) == (count if capped else count - 1)
        return key

    try:
        win.resize(1030, 720)
        wait(lambda: len(api.cards.rows) == 200)
        grid.setProperty("contentY", 1875)
        event(100)
        before = offset()
        with patch("bridge.SystemRandom", wraps=SystemRandom) as rng:
            click(find("randomButton"))
            assert len(set(batch())) == len(batch()) == 6
            click(find("reshuffle"))
            drawn = batch()
            assert len(set(drawn)) == 6
            click(find("pick" + str(drawn[0])))
            assert prop(viewer, "doc")["key"] == drawn[0]
            QTest.keyClick(win, Qt.Key.Key_Right)
            event()
            assert prop(viewer, "doc")["key"] == drawn[1]
            button = find("trashDetail")
            click(button)
            click(button)
            wait(lambda: batch() == drawn[:1] + drawn[2:])
            click(find("undoTrash"))
            wait(lambda: batch() == drawn)
            api.star(drawn[0])
            wait(lambda: prop(sheet, "batch")[0]["star"])
            assert batch() == drawn and rng.call_count == 2
            QTest.keyClick(win, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
            event(80)
            assert rng.call_count == 3 and len(set(batch())) == 6
            click(find("closeRecommendations"))
            assert offset() == before

        deleted = set()
        for capped in (False, True):
            if capped:
                data = api.db.execute("SELECT feature FROM stickers WHERE removed=0 LIMIT 1").fetchone()[0]
                api.ref = (None, np.frombuffer(data, dtype=np.float32))
                api.filter("", "image", "all", "", "latest")
                wait(lambda: len(api.cards.rows) == 60)
                grid.setProperty("contentY", 1875)
                event(100)
            for name in ("trashTile", "trashMenu", "trashDetail"):
                deleted.add(delete_from(name, capped))
            assert offset() == before
        assert len(deleted) == 6

        api.filter("", "all", "all", "", "latest")
        wait(lambda: len(api.cards.rows) == 194)
        grid.positionViewAtEnd()
        event(100)
        for _ in range(grid.property("cols") + 1):
            previous = offset()
            count = len(api.cards.rows)
            key = api.cards.rows[-1]["key"]
            assert api.remove(key, True, api.prepareRemoval(key))
            wait(lambda: len(api.cards.rows) == count - 1)
            assert 0 <= previous - offset() <= grid.property("cellHeight") and offset() > 0

        # Drawing ignores the active filter. A small library should return every
        # active item exactly once, without showing any cards from the bin.
        api.filter("", "all", "stars", "", "latest")
        wait(lambda: len(api.cards.rows) <= 1)
        QTest.keyClick(win, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
        wait(lambda: len(batch()) == 6)
        assert len(set(batch())) == 6 and not deleted.intersection(batch())
        click(find("closeRecommendations"))
        with api.db:
            api.db.execute("UPDATE stickers SET removed=1 WHERE id NOT IN "
                           "(SELECT id FROM stickers WHERE removed=0 LIMIT 3)")
        expected = {r[0] for r in api.db.execute("SELECT id FROM stickers WHERE removed=0")}
        assert len(expected) == 3
        assert {row["key"] for row in api.recommendations(True)} == expected
        with api.db:
            api.db.execute("UPDATE stickers SET removed=1")
        assert api.recommendations(True) == []
    except BaseException:
        traceback.print_exc()
        qt.exit(1)
        return
    qt.exit(0)


def run_isolated():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix="sticker-viewport-") as folder:
        os.environ.update(STICKER_BOX_DIR=folder, QT_QPA_PLATFORM="offscreen",
                          QT_QUICK_BACKEND="software",
                          QT_QPA_FONTDIR=str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
        logging.basicConfig(stream=sys.stderr, level=logging.ERROR)
        from PIL import Image
        import app
        import library as lib

        assert lib.ROOT == Path(folder).resolve() and not lib.DB.exists()
        lib.setup()
        with closing(lib.connect()) as db, db:
            for n in range(200):
                data = BytesIO()
                Image.new("RGB", (45, 56), (n, 142, 198)).save(data, "PNG")
                assert lib.add(db, data.getvalue()) == "added"
            db.execute("UPDATE stickers SET model=?, caption='', vector=X'00', "
                       "source_time=id, note='测试表情 '||id", (lib.semantic.MODEL_ID,))
        return app.run(exercise)


if __name__ == "__main__":
    sys.exit(run_isolated())
