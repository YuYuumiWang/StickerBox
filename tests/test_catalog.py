"""Run from the application directory with python -m unittest discover -s tests -v."""

from contextlib import closing
from importlib import util
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont


APP = Path(__file__).resolve().parents[1]
FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"


def load_catalog(root):
    # Load a private module so a cached application import cannot select the live DB.
    spec = util.spec_from_file_location("_catalog_test_library", APP / "library.py")
    module = util.module_from_spec(spec)
    with patch.dict(os.environ, STICKER_BOX_DIR=str(root)), patch.object(
        sys, "path", [str(APP), str(APP / "vendor"), *sys.path]
    ):
        spec.loader.exec_module(module)
    for path in (module.ROOT, module.DB, module.ORIG, module.PREV):
        if not path.resolve().is_relative_to(root.resolve()):
            raise RuntimeError("测试目录未生效，已停止运行")
    return module


def build_fixtures(folder):
    # Neutral file names keep the semantic tests independent of literal matches.
    emoji = ImageFont.truetype(str(FONTS / "seguiemj.ttf"), 154)
    for i, char in enumerate(("😎", "🍉", "🐱", "⚽"), 1):
        image = Image.new("RGB", (224, 224), "white")
        ImageDraw.Draw(image).text((112, 112), char, font=emoji, anchor="mm", embedded_color=True)
        image.save(folder / f"{i}.png")

    image = Image.new("RGB", (224, 224), "white")
    ImageDraw.Draw(image).polygon([(112, 20), (20, 204), (204, 204)], fill="green")
    image.save(folder / "5.png")

    title = Image.new("RGB", (520, 135), "white")
    font = ImageFont.truetype(str(FONTS / "msyh.ttc"), 64)
    ImageDraw.Draw(title).text((260, 67), "今天吃什么", font=font, anchor="mm", fill="black")
    title.save(folder / "6.png")

    frames = [Image.new("RGB", (150, 100), c) for c in ("purple", "yellow")]
    frames[0].save(folder / "7.gif", save_all=True, append_images=frames[1:], duration=200, loop=0)


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(prefix="sticker-catalog-test-")
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        cls.lib = load_catalog(base / "catalog")
        cls.lib.setup()
        cls.src = base / "samples"
        cls.src.mkdir()
        build_fixtures(cls.src)
        cls.first = cls.lib.import_all([cls.src])
        cls.errors = cls.lib.index_pending()

    def rows(self):
        with closing(self.lib.connect()) as db:
            return db.execute("SELECT * FROM stickers ORDER BY name").fetchall()

    def test_import_and_deduplication(self):
        self.assertEqual(self.first, dict(added=7, duplicate=0, failed=0, hidden=0))
        counts = self.lib.import_all([self.src, (self.src / "1.png").read_bytes()])
        self.assertEqual(counts, dict(added=0, duplicate=8, failed=0, hidden=0))
        self.assertEqual(len(self.rows()), 7)
        self.assertTrue(all(self.lib.preview(row).is_file() for row in self.rows()))

    def test_note_tags_and_mixed_search(self):
        tags = self.lib.clean_tags("周末， 日常 #周末、收藏")
        self.assertEqual(tags, "周末 日常 收藏")
        with closing(self.lib.connect()) as db, db:
            db.execute("UPDATE stickers SET note=?, tags=? WHERE name='3.png'",
                       ("下班啦 ABC", tags))
        for query in ("下班啦", "ＡｂＣ", "周末", "下班 收藏"):
            with self.subTest(query=query):
                hits = self.lib.rank(self.rows(), query, mode="text")
                self.assertEqual([row["name"] for row, _ in hits], ["3.png"])
        mixed = self.lib.rank(self.rows(), "下班啦")
        self.assertEqual(mixed[0][0]["name"], "3.png")
        self.assertEqual(len(mixed), len({row["id"] for row, _ in mixed}))

    def test_chinese_visual_search(self):
        if not self.lib.semantic.available():
            self.skipTest("没有安装可选的画面模型")
        self.assertEqual(self.errors, 0)
        rows = self.rows()
        self.assertTrue(all(row["vector"] for row in rows))
        for query, expected in (("戴墨镜的笑脸", "1.png"), ("西瓜", "2.png"),
                                ("足球", "4.png"), ("绿色三角形", "5.png")):
            with self.subTest(query=query):
                hits = self.lib.rank(rows, query, mode="visual")
                self.assertEqual(hits[0][0]["name"], expected)

    def test_without_model_files(self):
        with TemporaryDirectory(prefix="sticker-basic-") as folder:
            lib = load_catalog(Path(folder) / "catalog")
            lib.setup()
            with patch.object(lib.semantic, "_MODELS", Path(folder) / "missing"), \
                 patch.object(lib.ocr_local, "available", return_value=True), \
                 patch.object(lib.ocr_local, "recognize", return_value="本地检索"):
                lib.import_all([self.src / "1.png"])
                self.assertEqual(lib.index_pending(), 0)
                with closing(lib.connect()) as db:
                    rows = db.execute("SELECT * FROM stickers").fetchall()
                self.assertIsNone(rows[0]["vector"])
                self.assertEqual(lib.rank(rows, "本地检索")[0][1], "文字")
                with Image.open(self.src / "1.png") as image:
                    reference = lib.image_query(image)
                self.assertIsNone(reference[0])
                self.assertEqual(lib.rank(rows, reference=reference)[0][1], "相似")
            if lib.semantic.available():
                self.assertEqual(lib.index_pending(), 0)
                with closing(lib.connect()) as db:
                    row = db.execute("SELECT vector,caption FROM stickers").fetchone()
                self.assertIsNotNone(row["vector"])
                self.assertEqual(row["caption"], "本地检索")

    def test_resized_reference(self):
        for name in ("1.png", "2.png", "3.png", "4.png", "5.png"):
            with self.subTest(name=name), Image.open(self.src / name) as image:
                reference = self.lib.image_query(image.resize((48, 48)))
                hits = self.lib.rank(self.rows(), reference=reference)
                self.assertEqual(hits[0][0]["name"], name)

    def test_caption_search(self):
        if not self.lib.ocr_local.available():
            self.skipTest("Windows OCR 不可用")
        rows = self.rows()
        title = next(row for row in rows if row["name"] == "6.png")
        self.assertIn("今天吃什么", self.lib.fold(title["caption"]))
        hits = self.lib.rank(rows, "吃什么", mode="text")
        self.assertEqual(hits[0][0]["name"], "6.png")

    def test_gif_preservation(self):
        row = next(row for row in self.rows() if row["name"] == "7.gif")
        original = self.lib.original(row)
        self.assertTrue(row["animated"])
        self.assertEqual(original.read_bytes(), (self.src / "7.gif").read_bytes())
        with Image.open(original) as gif:
            self.assertEqual(gif.n_frames, 2)
            self.assertEqual(gif.info["duration"], 200)

    def test_qq_preview_upgrade(self):
        with TemporaryDirectory(prefix="sticker-upgrade-") as temp:
            root = Path(temp)
            lib = load_catalog(root / "data")
            lib.setup()
            source = root / "personal_emoji"
            thumb = source / "Thumb" / ("A" * 32 + ".png")
            original = source / "Ori" / ("a" * 32 + ".jpg")
            thumb.parent.mkdir(parents=True)
            original.parent.mkdir()
            Image.new("RGB", (48, 48), "blue").save(thumb)
            Image.new("RGB", (208, 208), "blue").save(original)
            with closing(lib.connect()) as db, db:
                self.assertEqual(lib.add(db, thumb), "added")
                self.assertEqual(db.execute("SELECT is_preview FROM stickers").fetchone()[0], 1)
                db.execute("UPDATE stickers SET note='测试',star=1,tags='开心'")
                self.assertEqual(lib.add(db, original), "added")
                self.assertEqual(lib.add(db, original), "duplicate")
                self.assertEqual(lib.add(db, thumb), "duplicate")
                rows = db.execute("SELECT note,star,tags,width,is_preview FROM stickers").fetchall()
                self.assertEqual([tuple(x) for x in rows], [("测试", 1, "开心", 208, 0)])


if __name__ == "__main__":
    unittest.main()
