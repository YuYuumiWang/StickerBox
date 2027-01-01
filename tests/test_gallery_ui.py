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

    def check_wheel():
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QWheelEvent

        surface = find("galleryWheel")
        bar = find("galleryScrollBar")
        qt.styleHints().setWheelScrollLines(3)  # Only this offscreen test process.
        point = grid.mapToScene(QPointF(72, 59))
        row = grid.property("cellHeight")
        bottom = grid.property("contentHeight") - grid.height()

        def send(dy=-120, pixels=0, dx=0, at=point):
            wheel = QWheelEvent(at, QPointF(win.mapToGlobal(at.toPoint())), QPoint(0, pixels),
                                QPoint(dx, dy), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
            wheel.setTimestamp(time.monotonic_ns() // 1_000_000)
            qt.sendEvent(win, wheel)

        def settled():
            wait(lambda: not surface.property("scrolling") and not grid.property("moving"))
            return offset()

        def near(y):
            actual = settled()
            assert abs(actual - y) <= 1, (actual, y)

        # Even if several messages arrive before a single frame renders,
        # keep the distance from all of them. Coalesced deltas also count.
        send()
        near(row / 2)
        send(120)
        near(0)
        for _ in range(6):
            send()
        burst = settled()
        assert 4 * row < burst <= 6 * row, (burst, row)
        send(720)
        near(0)
        send(-720)
        near(5.5 * row)
        send(720)
        near(0)

        # A fourth of a notch is not a whole notch. Pixel deltas take
        # precedence, and neither horizontal nor sidebar input moves the grid.
        for _ in range(4):
            send(-30)
        near(row / 2)
        send(-120, pixels=-11)
        send(0, dx=120)
        send(at=QPointF(65, 130))
        near(row / 2 + 11)
        send(-480)
        here = offset()
        send(120)
        near(here - row / 2)

        # At either edge, a turn in the other direction must respond at once.
        grid.setProperty("contentY", grid.property("originY") + bottom - 16)
        for _ in range(4):
            send()
        near(bottom)
        send(120)
        near(bottom - row / 2)
        grid.positionViewAtBeginning()
        event()
        send(120)
        near(0)

        # A click during scrolling must hit the tile under the pointer, not
        # a later one. A modal viewer must not scroll the grid behind it.
        pos = point.toPoint()
        QTest.mouseMove(win, pos)
        event()
        send(-360)
        assert surface.property("scrolling")
        QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, pos)
        assert not surface.property("scrolling")
        QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, pos)
        wait(lambda: viewer.property("visible"))
        assert prop(viewer, "doc")["key"] == api.cards.rows[0]["key"]
        send(-240)
        near(0)
        QTest.keyClick(win, Qt.Key_Escape)
        wait(lambda: not viewer.property("visible"))

        # The pending wheel action must not capture a drag or send a file.
        with patch("bridge.QDrag") as drag:
            drag.return_value.exec.return_value = Qt.IgnoreAction
            send(-240)
            QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, pos)
            QTest.mouseMove(win, pos + QPoint(18, 5))
            QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, pos + QPoint(18, 5))
            drag.return_value.exec.assert_called_once()
            assert not viewer.property("visible")
            near(0)

        # Drag the real scrollbar while the wheel animation is still pending.
        grip = bar.mapToScene(QPointF(bar.width() / 2, 4)).toPoint()
        send(-240)
        QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, grip)
        assert bar.property("pressed") and not surface.property("scrolling")
        end = grip + QPoint(0, 80)
        QTest.mouseMove(win, end)
        QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, end)
        assert settled() > row * 2
        grid.positionViewAtBeginning()
        event()
        win.setProperty("compact", True)
        event(50)
        send()
        near(grid.property("cellHeight") / 2)
        send(-240)
        win.setProperty("compact", False)
        event(50)
        assert not surface.property("scrolling")

        send(-360)
        api.filter("", "all", "stars", "", "latest")
        wait(lambda: not api.cards.rows)
        send()
        near(0)
        api.filter("", "all", "all", "", "latest")
        wait(lambda: len(api.cards.rows) == 200)
        near(0)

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
        check_wheel()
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
