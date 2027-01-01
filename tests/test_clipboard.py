"""Exercise the copy and paste paths without writing to the user's clipboard."""
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import bridge


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="sticker-copy-")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "表情.png"
        self.source = Image.new("RGBA", (4, 1))
        self.source.putdata([(53, 77, 99, 0), (210, 25, 7, 0),
                             (255, 0, 0, 128), (22, 35, 50, 255)])
        self.source.save(self.path)

    def copy(self, path, *, animated=False, as_file=False):
        target = Mock()
        target.row.return_value = {"animated": animated}
        app = self.enterContext(patch.object(bridge, "QApplication"))
        clip = app.clipboard.return_value
        with patch.object(bridge.lib, "original", return_value=path):
            bridge.Bridge.copy(target, 1, as_file)
        clip.setMimeData.assert_called_once()
        target.record.assert_called_once_with(1)
        mime = clip.setMimeData.call_args.args[0]
        clip.mimeData.return_value = mime
        clip.ownsClipboard.return_value = True
        clip.image.return_value = mime.imageData()
        return mime

    @unittest.skipUnless(sys.platform == "win32", "Windows clipboard formats")
    def test_transparent_png_and_opaque_bitmap(self):
        mime = self.copy(self.path)
        self.assertFalse(mime.hasUrls())
        self.assertEqual(mime.formats()[:2], ['application/x-qt-windows-mime;value="PNG"', "image/png"])
        for name in mime.formats()[:2]:
            with self.subTest(name=name), Image.open(BytesIO(bytes(mime.data(name)))) as png:
                self.assertEqual(png.size, self.source.size)
                self.assertEqual(png.convert("RGBA").tobytes(), self.source.tobytes())
        bitmap = mime.imageData()
        self.assertFalse(bitmap.hasAlphaChannel())
        self.assertEqual([bitmap.pixelColor(i, 0).getRgb() for i in range(4)],
                         [(255, 255, 255, 255), (255, 255, 255, 255),
                          (255, 127, 127, 255), (22, 35, 50, 255)])

    def test_pasting_our_copy_keeps_alpha(self):
        self.copy(self.path)
        data, = bridge.unpack_clipboard()
        with Image.open(BytesIO(data)) as pasted:
            self.assertEqual(pasted.convert("RGBA").tobytes(), self.source.tobytes())

    def test_opaque_image_keeps_colors(self):
        self.source.convert("RGB").save(self.path)
        mime = self.copy(self.path)
        bitmap = mime.imageData()
        for x in range(4):
            self.assertEqual(bitmap.pixelColor(x, 0).getRgb()[:3], self.source.getpixel((x, 0))[:3])

    def test_copy_original_file(self):
        mime = self.copy(self.path, as_file=True)
        self.assertFalse(mime.hasImage())
        copied, = bridge.unpack_clipboard()
        self.assertEqual(Path(copied), self.path)

    def test_animation_remains_a_file(self):
        path = self.path.with_suffix(".gif")
        self.source.save(path, save_all=True, append_images=[Image.new("RGB", (4, 1), "blue")])
        mime = self.copy(path, animated=True)
        self.assertFalse(mime.hasImage())
        copied, = bridge.unpack_clipboard()
        self.assertEqual(Path(copied), path)
