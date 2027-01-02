"""Drive the whole-library dialog in an isolated Qt application with generated files."""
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


class ClearLibraryUiTests(unittest.TestCase):
    def test_clear_library(self):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve())],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=40)
        self.assertEqual(result.returncode, 0, result.stdout.decode("utf8", errors="replace"))


def exercise(qt, win, api):
    from PySide6.QtCore import Qt, QPointF
    from PySide6.QtTest import QTest
    import library as lib

    def tree(node):
        yield node
        for child in node.childItems():
            yield from tree(child)

    def find(name):
        return next((c for c in tree(win.contentItem()) if c.objectName() == name and c.isVisible()), None)

    def wait(condition):
        deadline = time.monotonic() + 5
        while not condition():
            assert time.monotonic() < deadline, "UI timeout"
            time.sleep(.01)
            QTest.qWait(16)
        win.grabWindow()
        QTest.qWait(25)

    def click(name):
        item = find(name)
        assert item is not None and item.isEnabled(), name
        point = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
        assert 0 < point.x() < win.width() and 0 < point.y() < win.height()
        QTest.mouseMove(win, point)
        QTest.qWait(25)
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, point)
        QTest.qWait(50)

    def start_clear():
        click("helpButton")
        click("clearLibrary")
        wait(lambda: find("clearCount") is not None)
        assert not find("confirmClear").isEnabled()
        assert find("clearCount").property("text") == ""
        assert "3 张" in find("clearScope").property("text")
        assert "1 张星标" in find("clearScope").property("text")

    def enter_count():
        QTest.keyClick(win, Qt.Key_3)
        wait(lambda: find("confirmClear").isEnabled())

    def rows():
        return [tuple(r) for r in api.db.execute("SELECT * FROM stickers ORDER BY id")]

    try:
        assert qt.platformName() == "offscreen"
        win.resize(940, 620)
        wait(lambda: not api.busy and len(api.cards.rows) == 3)
        before = rows()
        assert not find("clearLibrary")
        assert not api.clearLibrary(0, "3")
        ticket = api.prepareClear()["ticket"]
        assert not api.clearLibrary(ticket, "1")
        assert not api.clearLibrary(ticket, "3")
        ticket = api.prepareClear()["ticket"]
        with patch("bridge.time.monotonic", return_value=time.monotonic() + 121):
            assert not api.clearLibrary(ticket, "3")
        with patch.object(api, "busy", True):
            assert not api.prepareClear()
        assert rows() == before

        # Show only one hit. Confirm the scope is still the entire library.
        win.setProperty("mode", "text")
        find("search").setProperty("text", "指定")
        wait(lambda: len(api.cards.rows) == 1)
        start_clear()
        ticket = api._clear[0]
        QTest.keyClick(win, Qt.Key_1)
        QTest.qWait(40)
        assert not find("confirmClear").isEnabled()
        click("cancelClear")
        assert not api.clearLibrary(ticket, "3")
        assert rows() == before
        start_clear()
        enter_count()
        QTest.keyClick(win, Qt.Key_Escape)
        wait(lambda: not find("clearCount"))
        assert api._clear is None and rows() == before

        start_clear()
        enter_count()
        click("confirmClear")
        wait(lambda: not api.cards.rows and find("undoTrash"))
        assert not api.recommendations(True)
        assert find("search").property("text") == ""
        assert rows()[-1] == before[-1]
        for i in (1, 2, 3):
            assert api.row(i)["removed"] and lib.original(api.row(i)).is_file()
        click("undoTrash")
        wait(lambda: len(api.cards.rows) == 3 and not api.busy)
        assert rows() == before

        win.resize(1230, 840)
        wait(lambda: find("helpButton").mapToScene(QPointF(0, 0)).y() > 650)
        start_clear()
        enter_count()
        click("confirmClear")
        wait(lambda: not api.cards.rows)
        click("helpButton")
        assert not find("clearLibrary").isEnabled()
        QTest.keyClick(win, Qt.Key_Escape)
        wait(lambda: not find("clearLibrary"))
        click("trashNav")
        wait(lambda: len(api.cards.rows) == 4 and find("restoreBatch"))
        assert "3 张" in find("restoreBatch").property("text")
        click("restoreBatch")
        wait(lambda: len(api.cards.rows) == 3 and not api.busy)
        assert rows() == before and not find("restoreBatch")
    except BaseException:
        traceback.print_exc()
        qt.exit(1)
        return
    qt.exit(0)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix="sticker-clear-ui-") as temp:
        folder = Path(temp).resolve()
        os.environ.update(STICKER_BOX_DIR=str(folder), QT_QPA_PLATFORM="offscreen",
                          QT_QUICK_BACKEND="software",
                          QT_QPA_FONTDIR=str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
        logging.basicConfig(stream=sys.stderr, level=logging.ERROR)
        from PIL import Image
        import app
        import library as lib
        import recycle

        assert lib.ROOT == folder and not lib.DB.exists()
        lib.setup()
        with closing(lib.connect()) as db, db:
            for color in ("teal", "blue", "pink", "yellow"):
                raw = BytesIO()
                Image.new("RGB", (64, 64), color).save(raw, "PNG")
                assert lib.add(db, raw.getvalue()) == "added"
            db.execute("UPDATE stickers SET caption='', source_time=id, model=?, vector=X'00'",
                       (lib.semantic.MODEL_ID,))
            db.execute("UPDATE stickers SET note='指定表情', star=1, tags='测试', uses=2 WHERE id=1")
            db.commit()
            assert recycle.move(db, 4, db.execute("SELECT digest FROM stickers WHERE id=4").fetchone()[0])
        sys.exit(app.run(exercise))
