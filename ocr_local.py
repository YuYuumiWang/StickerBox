"""Optional, on-device OCR for sticker captions. Pass the desired GIF frame."""

import logging
import re
import threading

from PIL import Image, ImageOps, ImageStat

_local = threading.local()
_log = logging.getLogger(__name__)
_cjk = r"[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff01-\uff60]"
_spaces = re.compile(rf"(?<={_cjk})\s+|\s+(?={_cjk})")


def _engine():
    # Keep native recognizers on the thread that created them. Loading lazily
    # lets the rest of the app work without the optional WinRT bindings.
    if not hasattr(_local, "engine"):
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine
            _local.engine = OcrEngine.try_create_from_language(Language("zh-Hans-CN"))
            if _local.engine is None:
                _local.engine = OcrEngine.try_create_from_user_profile_languages()
        except Exception:
            _log.debug("Windows OCR unavailable", exc_info=True)
            _local.engine = None
    return _local.engine


def available() -> bool:
    return _engine() is not None


def _prepare(image: Image.Image) -> Image.Image:
    # Enlarge small stickers for the minimum character size, bound the cost
    # for screenshots, and pad captions touching the border.
    size = max(image.size)
    if image.mode in ("P", "1"):
        image = image.convert("RGBA" if "transparency" in image.info else "L")
    if size < 420:
        scale = min(3 if size < 160 else 2, 420 / size)
    else:
        scale = min(1, 1500 / size)
    if scale != 1:
        dims = tuple(max(1, round(n * scale)) for n in image.size)
        image = image.resize(dims, Image.Resampling.LANCZOS)
    gray = image.convert("L")
    if "A" in image.getbands() or "transparency" in image.info:
        alpha = image.convert("RGBA").getchannel("A")
        if alpha.getextrema()[0] != 255:
            mask = alpha.point(lambda x: 255 if x >= 128 else 0)
            if mask.getbbox() is None:
                return Image.new("L", gray.size, 255)
            # Preserve white lettering on transparent backgrounds.
            bg = 0 if ImageStat.Stat(gray, mask).mean[0] > 160 else 255
            gray = Image.composite(gray, Image.new("L", gray.size, bg), alpha)
    border = 0 if ImageStat.Stat(gray.resize((16, 16))).mean[0] < 100 else 255
    return ImageOps.expand(gray, 12, fill=border)


def recognize(image: Image.Image) -> str:
    """Return searchable caption text, or an empty string if unavailable."""
    engine = _engine()
    if engine is None or min(image.size) < 2:
        return ""
    try:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import Buffer

        gray = _prepare(image)
        lo, hi = gray.getextrema()
        if hi - lo < 10:
            return ""
        data = Buffer(gray.width * gray.height)
        data.length = data.capacity
        memoryview(data)[:] = gray.tobytes()
        with SoftwareBitmap(BitmapPixelFormat.GRAY8, *gray.size) as bitmap:
            bitmap.copy_from_buffer(data)
            text = engine.recognize_async(bitmap).get().text
        # Windows inserts spaces between adjacent Chinese characters.
        return _spaces.sub("", " ".join(text.split()))
    except Exception:
        _log.debug("Could not read sticker caption", exc_info=True)
        return ""
