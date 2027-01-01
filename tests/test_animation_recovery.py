"""Restore real multi-frame data into existing QQ previews without changing identities."""
from contextlib import closing
import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import library
import qqfolders
import recycle


def animated_bytes():
    out = BytesIO()
    red = Image.new("RGB", (38, 32), "red")
    blue = Image.new("RGB", red.size, "blue")
    red.save(out, "GIF", save_all=True, append_images=[blue], duration=100, loop=0)
    return out.getvalue()


class AnimationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="sticker-animation-")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        root = self.folder / "library"
        self.enterContext(patch.multiple(library, ROOT=root, ORIG=root / "原图",
                                         PREV=root / "预览", DB=root / "stickers.sqlite3"))
        library.setup()
        self.db = self.enterContext(closing(library.connect()))
        self.cache = self.folder / "Tencent Files"
        self.enterContext(patch.object(qqfolders, "_roots", return_value=[self.cache]))
        self.raw = animated_bytes()
        self.code = hashlib.md5(self.raw, usedforsecurity=False).hexdigest()
        self.thumb = self.cache / "1" / qqfolders._PERSONAL / "Thumb" / (self.code.upper() + ".png")
        self.thumb.parent.mkdir(parents=True)
        Image.new("RGBA", (62, 62), (0, 0, 255, 200)).save(self.thumb)
        self.photo = self.cache / "2" / qqfolders._PERSONAL / "Ori" / (self.code + ".jpg")
        self.photo.parent.mkdir(parents=True)
        self.photo.write_bytes(self.raw)
        self.assertEqual(library.add(self.db, self.thumb), "added")
        with self.db:
            self.db.execute("""UPDATE stickers SET note='原备注',tags='测试',uses=7,used=35,star=1,
                               source_time=9,imported=81,caption='旧识别结果',model='old',vector=X'AA'""")
        self.before = self.row()
        self.targets = library.preview_targets(self.db)

    def row(self):
        return self.db.execute("SELECT * FROM stickers WHERE id=1").fetchone()

    def assert_unchanged(self):
        self.assertEqual(dict(self.row()), dict(self.before))
        self.assertEqual(self.db.execute("SELECT count(*) FROM stickers").fetchone()[0], 1)
        self.assertEqual(library.original(self.before).read_bytes(), self.thumb.read_bytes())

    def check_restored(self):
        current = self.row()
        for key in ("id", "star", "tags", "note", "uses", "used", "imported", "source_time"):
            self.assertEqual(current[key], self.before[key], key)
        self.assertEqual((current["animated"], current["is_preview"], current["ext"]), (1, 0, "gif"))
        self.assertEqual((current["width"], current["height"]), (38, 32))
        self.assertIsNone(current["vector"])
        self.assertIsNone(current["model"])
        self.assertIsNone(current["caption"])
        self.assertEqual(library.original(current).read_bytes(), self.raw)
        with Image.open(library.original(current)) as img:
            self.assertEqual(img.n_frames, 2)
        self.assertEqual(library.original(self.before).read_bytes(), self.thumb.read_bytes())
        self.assertTrue(library.preview(self.before).exists())
        self.assertEqual(self.db.execute("SELECT count(*) FROM replaced_previews").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM stickers").fetchone()[0], 1)
        self.assertFalse(library.preview_targets(self.db))
        self.assertEqual(self.photo.read_bytes(), self.raw)

    def test_personal_only_exact_lookup_and_recovery(self):
        for sub in ("Emoji/emoji-recv", "Pic/0000-01/Ori"):
            other = self.cache / "1/nt_qq/nt_data" / sub / self.photo.name
            other.parent.mkdir(parents=True)
            other.write_bytes(self.raw)
        (self.photo.parent / "unrelated.gif").write_bytes(self.raw)
        candidates = qqfolders.animation_candidates(set(self.targets))
        self.assertEqual(candidates, {self.code: [self.photo]})
        result = library.recover_animations(self.db, self.targets, candidates)
        self.assertEqual(result["restored"], [1])
        self.check_restored()
        again = library.recover_animations(self.db, self.targets, candidates)
        self.assertFalse(again["restored"])
        self.check_restored()

    def test_manual_import_recognizes_renamed_original(self):
        renamed = self.folder / "原件.bin.jpg"
        renamed.write_bytes(self.raw)
        self.assertEqual(library.add(self.db, renamed), "added")
        self.check_restored()

    def test_reimporting_preview_does_not_mark_it_as_original(self):
        self.assertEqual(library.add(self.db, self.thumb.read_bytes()), "duplicate")
        self.assert_unchanged()

    def test_newer_edits_win_during_recovery(self):
        with self.db:
            self.db.execute("UPDATE stickers SET note='刚修改',star=0,uses=12 WHERE id=1")
        result = library.recover_animations(self.db, self.targets, {self.code: [self.photo]})
        self.assertEqual(result["restored"], [1])
        row = self.row()
        self.assertEqual((row["note"], row["star"], row["uses"]), ("刚修改", 0, 12))

    def test_original_already_in_library_is_not_duplicated_or_merged(self):
        self.assertEqual(library.add(self.db, self.raw), "added")
        result = library.recover_animations(self.db, self.targets, {self.code: [self.photo]})
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(dict(self.row()), dict(self.before))
        self.assertEqual(self.db.execute("SELECT count(*) FROM stickers").fetchone()[0], 2)

    def test_same_number_wrong_name_or_hash_does_not_match(self):
        altered = self.photo.with_suffix(".gif")
        altered.write_bytes(self.raw + b"altered")
        self.assertEqual(library.add(self.db, altered, expected_preview=self.before), "mismatch")
        self.assert_unchanged()
        with self.db:
            self.db.execute("UPDATE stickers SET name=?", (self.code + ".other.png",))
        self.assertFalse(library.preview_targets(self.db))
        self.assertFalse(library.recover_animations(self.db, self.targets,
                                                   {self.code: [self.photo]})["restored"])
        self.assertEqual(self.row()["digest"], self.before["digest"])
        self.assertEqual(self.row()["is_preview"], 1)

    def test_wrong_bytes_and_missing_file_cannot_replace(self):
        wrong = self.folder / self.photo.name
        wrong.write_bytes(self.raw + b"not the original")
        result = library.recover_animations(self.db, self.targets, {self.code: [wrong, self.folder / "missing"]})
        self.assertFalse(result["restored"])
        self.assert_unchanged()
        result = library.recover_animations(self.db, self.targets, {self.code: [wrong, self.photo]})
        self.assertEqual(result["restored"], [1])
        self.check_restored()

    def test_verified_but_static_file_is_not_an_animation(self):
        still = self.folder / "one.gif"
        Image.new("RGB", (60, 60), "red").save(still)
        code = hashlib.md5(still.read_bytes(), usedforsecurity=False).hexdigest()
        with self.db:
            self.db.execute("UPDATE stickers SET name=?", (code + ".png",))
        self.before = self.row()
        result = library.recover_animations(self.db, library.preview_targets(self.db), {code: [still]})
        self.assertEqual(result["still"], 1)
        self.assert_unchanged()

    def test_stale_or_removed_rows_are_never_recovered(self):
        self.assertTrue(recycle.move(self.db, 1, self.before["digest"]))
        self.assertFalse(library.preview_targets(self.db))
        self.before = self.row()
        result = library.recover_animations(self.db, self.targets, {self.code: [self.photo]})
        self.assertFalse(result["restored"])
        self.assert_unchanged()
        self.assertTrue(recycle.restore(self.db, 1))
        with self.db:
            self.db.execute("UPDATE stickers SET is_preview=0 WHERE id=1")
        self.before = self.row()
        self.assertEqual(library.recover_animations(self.db, self.targets, {self.code: [self.photo]})["skipped"], 1)
        self.assert_unchanged()

    def test_bad_later_frame_keeps_the_preview(self):
        with patch.object(library, "_check_animation", side_effect=OSError("incomplete")):
            result = library.recover_animations(self.db, self.targets, {self.code: [self.photo]})
        self.assertEqual(result["failed"], 1)
        self.assert_unchanged()

    def test_target_selection_and_user_cancellation(self):
        self.assertEqual(set(library.preview_targets(self.db, 1)), {self.code})
        self.assertFalse(library.preview_targets(self.db, 2))
        result = library.recover_animations(self.db, self.targets, {self.code: [self.photo]}, stop=lambda: True)
        self.assertFalse(result["restored"])
        self.assert_unchanged()


if __name__ == "__main__":
    unittest.main()
