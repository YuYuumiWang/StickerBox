"""Run against disposable catalogues only. No live image or database is touched."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import bridge
import recycle
if __package__:
    from .test_catalog import load_catalog
else:
    from test_catalog import load_catalog


class RecycleTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(prefix="sticker-recycle-"))
        self.base = Path(folder)
        self.lib = load_catalog(self.base / "图库")
        self.lib.setup()
        self.db = self.enterContext(closing(self.lib.connect()))
        self.source = self.base / "外部源文件.png"
        Image.new("RGB", (12, 16), "teal").save(self.source)
        self.assertEqual(self.lib.add(self.db, self.source), "added")
        with self.db:
            self.db.execute("""UPDATE stickers SET note='测试表情',tags='蓝色',star=1,uses=3,
                            used=4,caption='测试',vector=X'1122',model=? WHERE id=1""",
                            (self.lib.semantic.MODEL_ID,))
        self.original = self.get()
        self.raw = self.lib.original(self.original)
        self.preview = self.lib.preview(self.original)
        self.assertTrue(self.raw.parent == self.lib.ORIG and self.preview.parent == self.lib.PREV)
        self.clock = self.enterContext(patch.object(recycle, "time"))
        self.start = 1_800_000_000_123_456_789
        self.clock.time_ns.return_value = self.start
        self.end = self.start + 3_600_000_000_000

    def get(self, key=1):
        return self.db.execute("SELECT * FROM stickers WHERE id=?", (key,)).fetchone()

    def move(self, key=1):
        self.assertTrue(recycle.move(self.db, key, self.get(key)["digest"]))

    def add_more(self, count=2):
        for i in range(count):
            image = self.base / f"extra-{i}.png"
            Image.new("RGB", (18, 12), (35, 72, i)).save(image)
            self.assertEqual(self.lib.add(self.db, image), "added")

    def test_clear_preserves_old_trash_and_restores_only_batch_after_restart(self):
        self.add_more(3)
        self.move(2)
        prior = dict(self.get(2))
        with self.db:
            self.db.execute("UPDATE stickers SET removed=1,removed_at=NULL WHERE id=4")
        snapshot = recycle.active_items(self.db)
        self.clock.time_ns.return_value += 10_000_000_000
        token = recycle.move_all(self.db, snapshot)
        self.assertTrue(token)
        self.assertFalse(recycle.active_items(self.db))
        self.assertFalse(recycle.move_all(self.db, snapshot))
        self.assertFalse(recycle.move_all(self.db, ()))
        self.assertEqual(self.get(1)["removed_at"], self.get(3)["removed_at"])
        self.assertEqual(dict(self.get(2)), prior)
        self.assertIsNone(self.get(4)["removed_at"])
        self.assertTrue(self.raw.is_file() and self.preview.is_file())
        self.lib.setup()
        with closing(self.lib.connect()) as reopened:
            batch = recycle.latest_batch(reopened, self.start - recycle.HOUR_NS)
            self.assertEqual((batch["token"], batch["count"]), (token, 2))
            self.assertEqual(recycle.restore_batch(reopened, ""), 0)
            self.assertEqual(recycle.restore_batch(reopened, token), 2)
            self.assertEqual(recycle.restore_batch(reopened, token), 0)
        self.assertEqual(dict(self.get()), dict(self.original))
        self.assertEqual(dict(self.get(2)), prior)
        self.assertTrue(self.get(4)["removed"])
        self.clock.time_ns.return_value = self.end
        self.assertEqual(recycle.due_keys(self.db), [2])

    def test_clear_rejects_changed_set_even_when_counts_are_equal(self):
        self.add_more()
        self.move(3)
        expected = recycle.active_items(self.db)
        self.move(2)
        self.assertTrue(recycle.restore(self.db, 3))
        self.assertEqual(len(expected), len(recycle.active_items(self.db)))
        self.assertFalse(recycle.move_all(self.db, expected))
        expected = recycle.active_items(self.db)
        with self.db:
            self.db.execute("UPDATE stickers SET star=1-star WHERE id=3")
        self.assertFalse(recycle.move_all(self.db, expected))
        expected = recycle.active_items(self.db)
        with self.db:
            self.db.execute("UPDATE stickers SET digest=? WHERE id=3", ("a" * 64,))
        self.assertFalse(recycle.move_all(self.db, expected))
        self.assertEqual(len(recycle.active_items(self.db)), 2)

    def test_batch_cannot_restore_an_individually_deleted_or_newer_item(self):
        self.add_more()
        first = recycle.move_all(self.db, recycle.active_items(self.db))
        self.assertTrue(recycle.restore(self.db, 1))
        self.move(1)  # Even an identical timestamp is not a batch identifier.
        self.assertTrue(recycle.restore(self.db, 2))
        self.clock.time_ns.return_value += 5
        second = recycle.move_all(self.db, recycle.active_items(self.db))
        self.assertNotEqual(first, second)
        self.assertEqual(recycle.latest_batch(self.db, 0)["token"], second)
        self.assertEqual(recycle.restore_batch(self.db, first), 1)
        self.assertTrue(self.get(1)["removed"] and self.get(2)["removed"])
        self.assertFalse(self.get(3)["removed"])
        self.assertEqual(recycle.restore_batch(self.db, second), 1)
        self.assertTrue(self.get(1)["removed"])

    def test_batch_becomes_irrecoverable_at_the_exact_deadline(self):
        self.add_more()
        token = recycle.move_all(self.db, recycle.active_items(self.db))
        self.clock.time_ns.return_value = self.end - 1
        self.assertTrue(recycle.restore(self.db, 2))
        self.assertEqual(recycle.latest_batch(self.db, self.start - 1)["count"], 2)
        self.clock.time_ns.return_value = self.end
        self.assertFalse(recycle.latest_batch(self.db, self.start))
        self.assertEqual(recycle.restore_batch(self.db, token), 0)
        self.assertEqual(recycle.purge(self.db, [1, 2, 3]), (2, 0))
        self.assertIsNone(self.get(1))
        self.assertTrue(self.lib.original(self.get(2)).is_file())
        self.assertFalse(self.preview.exists() or self.raw.exists())
        self.assertTrue(self.source.is_file())

    def test_partial_bulk_move_is_rolled_back(self):
        self.add_more()
        items = recycle.active_items(self.db)
        self.db.execute("""CREATE TEMP TRIGGER skip_one BEFORE UPDATE OF removed ON stickers
                          WHEN NEW.id=2 BEGIN SELECT RAISE(IGNORE); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            recycle.move_all(self.db, items)
        self.assertEqual(recycle.active_items(self.db), items)
        self.assertFalse(recycle.latest_batch(self.db, 0))
        self.assertIsNone(recycle.delay_ms(self.db))

    def test_precise_expiry_and_file_ownership(self):
        self.move()
        self.clock.time_ns.return_value = self.end - 1
        self.assertEqual(recycle.delay_ms(self.db), 1)
        self.assertEqual(recycle.due_keys(self.db), [])
        self.assertEqual(recycle.purge(self.db, [1]), (0, 0))
        self.assertTrue(self.raw.exists() and self.preview.exists())
        self.clock.time_ns.return_value = self.end
        self.assertFalse(recycle.restore(self.db, 1))
        self.assertEqual(recycle.due_keys(self.db), [1])
        self.assertEqual(recycle.purge(self.db, [1]), (1, 0))
        self.assertFalse(self.raw.exists() or self.preview.exists())
        self.assertIsNone(self.get())
        self.assertTrue(self.source.is_file())
        self.assertEqual(recycle.purge(self.db, [1]), (0, 0))
        self.assertIsNone(recycle.delay_ms(self.db))
        self.assertEqual(self.db.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_restore_cancels_original_deadline_and_preserves_metadata(self):
        self.move()
        self.clock.time_ns.return_value = self.end - 1
        self.assertTrue(recycle.restore(self.db, 1))
        self.assertEqual(dict(self.original), dict(self.get()))
        self.assertFalse(recycle.restore(self.db, 1))
        self.move()
        self.clock.time_ns.return_value = self.end
        self.assertEqual(recycle.purge(self.db, [1]), (0, 0))
        self.assertEqual(self.get()["removed_at"], self.end - 1)
        self.assertTrue(self.raw.exists() and self.preview.exists())

    def test_stale_or_repeated_request_does_not_retarget_or_extend(self):
        self.assertFalse(recycle.move(self.db, 1, "0" * 64))
        self.assertEqual(self.get()["removed"], 0)
        self.move()
        self.clock.time_ns.return_value = self.end - 2
        self.assertFalse(recycle.move(self.db, 1, self.original["digest"]))
        self.assertEqual(self.get()["removed_at"], self.start)
        self.assertEqual(self.lib.add(self.db, self.source), "hidden")
        self.assertEqual(self.get()["digest"], self.original["digest"])

    def test_reopen_and_independent_deadlines(self):
        self.move()
        other = self.base / "另一张.png"
        Image.new("RGB", (15, 10), "pink").save(other)
        self.lib.add(self.db, other)
        self.clock.time_ns.return_value = self.start + 1_500_000_000
        self.move(2)
        self.lib.setup()
        self.clock.time_ns.return_value = self.end
        with closing(self.lib.connect()) as db:
            self.assertEqual(recycle.due_keys(db), [1])
            self.assertEqual(recycle.delay_ms(db, retry=True), 1500)
            self.assertEqual(recycle.purge(db, [1, 2]), (1, 0))
            self.assertTrue(recycle.restore(db, 2))
        self.assertIsNone(self.get())
        self.assertTrue(self.lib.original(self.get(2)).exists())

    def test_unavailable_file_can_be_retried_after_partial_cleanup(self):
        self.move()
        self.clock.time_ns.return_value = self.end
        unlink = Path.unlink

        def busy(path, *args, **kwargs):
            if path == self.preview:
                raise PermissionError("模拟被占用的预览")
            return unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", busy):
            self.assertEqual(recycle.purge(self.db, [1], quiet=True), (0, 1))
        self.assertFalse(self.raw.exists())
        self.assertTrue(self.preview.exists())
        self.assertFalse(recycle.restore(self.db, 1))
        self.assertEqual(self.lib.add(self.db, self.source), "hidden")
        self.assertTrue(recycle.delay_ms(self.db, retry=True) >= 1000)
        self.assertEqual(recycle.purge(self.db, [1]), (1, 0))
        self.assertIsNone(self.get())
        self.assertFalse(self.preview.exists())

    def test_invalid_digest_and_extension_never_escape_library(self):
        self.move()
        self.clock.time_ns.return_value = self.end
        for digest, ext in (("../../外部源文件", "png"), (self.original["digest"], "../test")):
            with self.subTest(digest=digest, ext=ext):
                with self.db:
                    self.db.execute("UPDATE stickers SET digest=?,ext=? WHERE id=1", (digest, ext))
                self.assertEqual(recycle.purge(self.db, [1], quiet=True), (0, 1))
                self.assertTrue(self.source.exists() and self.raw.exists() and self.preview.exists())

    def test_legacy_entries_have_no_invented_removal_time(self):
        with self.db:
            self.db.execute("DROP INDEX trash_dates")
            self.db.execute("ALTER TABLE stickers DROP COLUMN removed_at")
            self.db.execute("ALTER TABLE stickers DROP COLUMN removal_batch")
            self.db.execute("UPDATE stickers SET removed=1")
        self.lib.setup()
        self.lib.setup()
        self.assertIsNone(self.get()["removed_at"])
        self.assertIsNone(self.get()["removal_batch"])
        self.assertIsNone(recycle.delay_ms(self.db))
        self.assertEqual(recycle.due_keys(self.db), [])
        self.assertTrue(recycle.restore(self.db, 1))
        self.move()
        self.assertEqual(self.get()["removed_at"], self.start)

    def test_qq_upgrade_cannot_replace_trashed_preview(self):
        root = self.base / "personal_emoji"
        thumb = root / "Thumb" / ("B" * 32 + ".png")
        full = root / "Ori" / ("b" * 32 + ".jpg")
        thumb.parent.mkdir(parents=True)
        full.parent.mkdir()
        Image.new("RGB", (20, 20), "red").save(thumb)
        Image.new("RGB", (40, 40), "red").save(full)
        self.assertEqual(self.lib.add(self.db, thumb), "added")
        self.move(2)
        old = dict(self.get(2))
        self.assertEqual(self.lib.add(self.db, full), "hidden")
        self.assertEqual(dict(self.get(2)), old)
        self.assertTrue(recycle.restore(self.db, 2))
        self.assertEqual(self.lib.add(self.db, full), "added")
        upgraded = self.get(2)
        self.assertEqual(upgraded["width"], 40)
        self.move(2)
        self.clock.time_ns.return_value = self.end
        self.assertEqual(recycle.purge(self.db, [2]), (1, 0))
        for r in (old, upgraded):
            self.assertFalse(self.lib.original(r).exists() or self.lib.preview(r).exists())
        self.assertEqual(self.db.execute("SELECT count(*) FROM replaced_previews").fetchone()[0], 0)
        self.assertTrue(thumb.exists() and full.exists() and self.raw.exists())

    def test_reused_preview_is_not_deleted_with_another_sticker(self):
        other = self.base / "another.png"
        Image.new("RGB", (20, 20), "blue").save(other)
        self.assertEqual(self.lib.add(self.db, other), "added")
        with self.db:
            self.db.execute("INSERT INTO replaced_previews VALUES(2,?,?)",
                            (self.original["digest"], self.original["ext"]))
        self.move(2)
        self.clock.time_ns.return_value = self.end
        self.assertEqual(recycle.purge(self.db, [2]), (1, 0))
        self.assertTrue(self.raw.exists() and self.preview.exists())
        self.assertEqual(dict(self.get()), dict(self.original))

    def test_counts_tags_search_and_expiry_before_sweep(self):
        def query(section):
            return bridge.search(("测试", "text", section, "", "latest"), None)

        with patch.object(bridge, "lib", self.lib), patch.object(bridge, "time", self.clock):
            self.move()
            for section in ("all", "stars", "recent", "blank", "animated"):
                stats, cards = query(section)
                self.assertEqual(cards, [])
                self.assertEqual((stats["total"], stats["stars"], stats["deleted"], stats["tags"]),
                                 (0, 0, 1, []))
            stats, cards = query("deleted")
            self.assertEqual(cards[0]["expiresAt"], (self.end + 999_999) // 1_000_000)
            self.clock.time_ns.return_value = self.end
            stats, cards = query("deleted")
            self.assertEqual((stats["deleted"], cards), (0, []))
            self.assertTrue(self.raw.exists())
