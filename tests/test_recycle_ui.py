"""A separate offscreen Qt process exercises the real buttons and expiry timer."""
from contextlib import closing
import io
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import traceback
import unittest


class RecycleUiTests(unittest.TestCase):
    def test_recycle_workflow(self):
        test = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve())],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        self.assertEqual(test.returncode, 0, test.stdout.decode("utf8", errors="replace"))


def exercise(qt, win, api):
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    import library as lib
    import recycle

    def wait_for(condition):
        deadline = time.monotonic() + 4
        while not condition():
            assert time.monotonic() < deadline, "UI did not reach the expected state"
            time.sleep(.01)  # Let the search and cleanup workers run.
            QTest.qWait(10)
        win.grabWindow()
        QTest.qWait(20)

    def tree(item):
        yield item
        for child in item.childItems():
            yield from tree(child)

    def button(name):
        matches = [c for c in tree(win.contentItem()) if c.objectName() == name and c.isVisible()]
        assert len(matches) == 1, (name, len(matches))
        return matches[0]

    def click(item, mouse=Qt.MouseButton.LeftButton):
        pos = (item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
               if isinstance(item, QQuickItem) else item)
        QTest.mouseMove(win, pos)
        QTest.qWait(30)
        QTest.mouseClick(win, mouse, Qt.KeyboardModifier.NoModifier, pos)
        QTest.qWait(50)
        win.grabWindow()

    def confirm(name, key):
        btn = button(name)
        assert btn.property("stickerKey") == key
        click(btn)
        assert btn.property("armed") and not api.row(key)["removed"]
        click(btn)
        assert api.row(key)["removed"]

    try:
        assert qt.platformName() == "offscreen"
        wait_for(lambda: len(api.cards.rows) == 3)
        grid = win.findChild(QQuickItem, "grid")
        viewer = win.findChild(QObject, "viewer")
        first = grid.mapToScene(QPointF(grid.property("cellWidth")/2, 60)).toPoint()
        assert not api.remove(3, True)  # No direct one-click bypass.
        QTest.mouseMove(win, first)
        QTest.qWait(60)
        btn = button("trashTile")
        click(btn)
        assert btn.property("armed")
        QTest.keyClick(win, Qt.Key.Key_Escape)
        assert not btn.property("armed") and not api.row(3)["removed"]
        confirm("trashTile", 3)
        wait_for(lambda: len(api.cards.rows) == 2)
        click(button("undoTrash"))
        wait_for(lambda: len(api.cards.rows) == 3)
        assert api.row(3)["removed_at"] is None

        click(first, Qt.MouseButton.RightButton)
        confirm("trashMenu", 3)
        wait_for(lambda: len(api.cards.rows) == 2)
        click(first)
        assert button("memo").setProperty("text", "备注要保留")
        confirm("trashDetail", 2)
        wait_for(lambda: len(api.cards.rows) == 1)
        click(button("trashNav"))
        wait_for(lambda: len(api.cards.rows) == 2)
        assert [r["key"] for r in api.cards.rows] == [2, 3]
        click(first)
        assert "剩余" in button("detailCountdown").property("text")
        click(button("trashDetail"))
        wait_for(lambda: len(api.cards.rows) == 1)
        assert api.row(2)["note"] == "备注要保留" and not api.row(2)["removed"]

        click(first)
        assert viewer.property("visible") and api.row(3)["animated"]
        file, thumb = lib.original(api.row(3)), lib.preview(api.row(3))
        with api.db:
            api.db.execute("UPDATE stickers SET removed_at=? WHERE id=3",
                           (time.time_ns() - recycle.HOUR_NS + 400_000_000,))
        api.checkTrash()
        wait_for(lambda: not api.cards.rows and not api._cleaning)
        assert not viewer.property("visible") and not file.exists() and not thumb.exists()
        assert not api.remove(3, False)
        assert api.db.execute("SELECT count(*) FROM stickers").fetchone()[0] == 2
    except BaseException:
        traceback.print_exc()
        qt.exit(1)
        return
    qt.exit(0)


def run_isolated():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix="sticker-recycle-ui-") as folder:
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
            for color in ("teal", "green", "red"):
                frame = Image.new("RGB", (40, 30), color)
                data = io.BytesIO()
                if color == "red":
                    frame.save(data, "GIF", save_all=True, loop=0, duration=100,
                               append_images=[Image.new("RGB", frame.size, "blue")])
                else:
                    frame.save(data, "PNG")
                assert lib.add(db, data.getvalue()) == "added"
            db.execute("UPDATE stickers SET model=?, caption='', vector=X'00', source_time=id",
                       (lib.semantic.MODEL_ID,))
        return app.run(exercise)


if __name__ == "__main__":
    sys.exit(run_isolated())
