"""Discover QQ NT personal emoji originals, without reading accounts or chat DBs."""

from __future__ import annotations

import configparser
import ctypes
import os
from pathlib import Path


_PERSONAL = Path("nt_qq", "nt_data", "Emoji", "personal_emoji")
_PICTURES = {".jpeg", ".jpg", ".jpe", ".jfif", ".gif", ".png", ".apng",
             ".webp", ".bmp", ".avif"}


def _local(path: Path) -> bool:
    """Do not try UNC shares or network drives from a relocated QQ profile."""
    if not path.is_absolute():
        return False
    if os.name != "nt":
        return True
    return (len(path.drive) == 2
            and ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3, 6))


def _documents() -> Path:
    if os.name == "nt":
        buf = ctypes.create_unicode_buffer(32768)
        # CSIDL_PERSONAL honors redirected Documents folders.
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
            return Path(buf.value)
    return Path.home() / "Documents"


def _configured_root() -> Path | None:
    public = Path(os.environ.get("PUBLIC", r"C:\Users\Public"))
    ini = public / "Documents" / "Tencent" / "QQ" / "UserDataInfo.ini"
    try:
        raw = ini.read_bytes()
    except OSError:
        return None
    for encoding in ("utf-8-sig", "utf-16", "gb18030"):
        config = configparser.ConfigParser(interpolation=None)
        try:
            config.read_string(raw.decode(encoding))
            value = config.get("UserDataSet", "UserDataSavePath", fallback="")
        except (UnicodeError, configparser.Error):
            continue
        value = os.path.expandvars(value.strip().strip('"'))
        if value and "\0" not in value:
            return Path(value)
    return None


def _roots():
    home = Path.home()
    configured = _configured_root()
    if configured:
        yield configured
        if configured.name.lower() != "tencent files":
            yield configured / "Tencent Files"
    yield _documents() / "Tencent Files"
    yield home / "QQ聊天记录" / "Tencent Files"
    yield home / "QQChatHistory" / "Tencent Files"
    yield home / "Tencent Files"


def _folder(path: Path) -> bool:
    return (not path.is_symlink() and not getattr(path, "is_junction", lambda: False)()
            and path.is_dir())


def _is_picture(file: Path) -> bool:
    if file.is_symlink() or not file.is_file() or file.stat().st_size == 0:
        return False
    # QQ can save GIF data under a .jpg name. Decode by content on import.
    ext = file.suffix.lower()
    if ext in _PICTURES:
        return True
    if ext not in ("", ".dat"):
        return False
    with file.open("rb") as reader:
        header = reader.read(12)
    return (header.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n",
                               b"GIF87a", b"GIF89a", b"BM"))
            or header.startswith(b"RIFF") and header[8:] == b"WEBP"
            or header[4:] in (b"ftypavif", b"ftypavis"))


def _personal_folder(path: str) -> Path | None:
    folder = Path(path)
    if folder.name.lower() == "ori":
        folder = folder.parent
    if not _local(folder) or not folder.match(str(_PERSONAL)):
        return None
    if not folder.parents[3].name.isdecimal():
        return None
    try:
        if any(not _folder(p) for p in [folder, *folder.parents[:4]]):
            return None
    except OSError:
        return None
    return folder


def _files(folder: Path) -> list[str]:
    pictures = []
    try:
        for file in folder.iterdir():
            try:
                if _is_picture(file):
                    pictures.append(str(file))
            except OSError:
                continue
    except OSError:
        return []
    return sorted(pictures)


def list_files(path: str) -> list[str]:
    """Return local originals only. Never recurse into Thumb, Pic, or emoji-recv."""
    folder = _personal_folder(path)
    if folder is None:
        return []
    originals = folder / "Ori"
    return _files(originals if _folder(originals) else folder)


def list_previews(path: str) -> list[str]:
    """From the same personal cache return PNG previews without local originals."""
    folder = _personal_folder(path)
    if folder is None or not _folder(folder / "Thumb"):
        return []
    known = {Path(name).stem.casefold() for name in list_files(path)}
    return [name for name in _files(folder / "Thumb")
            if name.lower().endswith(".png") and Path(name).stem.casefold() not in known]


def animation_candidates(identifiers: set[str]) -> dict[str, list[Path]]:
    """Look up only named entries already in the catalogue, in personal caches.

    A different local QQ profile or an older copy may hold the original.
    Never use a filename extension as proof of either identity or animation.
    """
    if not identifiers:
        return {}
    matches = {}
    seen = set()
    for root in _roots():
        if root in seen or not _local(root):
            continue
        seen.add(root)
        try:
            if not _folder(root):
                continue
            accounts = list(root.iterdir())
        except OSError:
            continue
        for account in accounts:
            if not account.name.isdecimal():
                continue
            folder = _personal_folder(str(account / _PERSONAL))
            if folder is None:
                continue
            try:
                originals = folder / "Ori"
                if not _folder(originals):
                    originals = folder
                for f in originals.iterdir():
                    key = f.stem.casefold()
                    if key not in identifiers or f.suffix.lower() not in _PICTURES | {"", ".dat"}:
                        continue
                    if not f.is_symlink() and f.is_file():
                        matches.setdefault(key, []).append(f)
            except OSError:
                continue
    return matches


def discover() -> list[dict]:
    """Locate original caches by account. Prefer configured root over backups."""
    sources = []
    seen = set()
    for root in _roots():
        if root in seen or not _local(root):
            continue
        seen.add(root)
        try:
            if not _folder(root):
                continue
            accounts = list(root.iterdir())
        except OSError:
            continue
        found = []
        for account in accounts:
            if not account.name.isdecimal():
                continue
            folder = account / _PERSONAL
            files = list_files(str(folder))
            if not files:
                continue
            masked = "••••" + account.name[-4:] if len(account.name) > 4 else "••••"
            drive = root.drive.rstrip(":")
            origin = f"{drive} 盘" if drive else "本地"
            if sources:
                origin += " · 其他目录"
            found.append({
                "label": f"QQ {masked}（{origin}）",
                "path": str(Path(files[0]).parent),
                "count": len(files),
            })
        sources.extend(sorted(found, key=lambda item: -item["count"]))
    return sources
