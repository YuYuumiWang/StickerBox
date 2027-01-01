"""Read-only desktop catalogue -> authenticated, encrypted Android transfer files.
This module never runs the desktop application's importer or its cleanup worker.
"""
from __future__ import annotations
import ctypes
import hashlib
import json
import os
import re
import secrets
import sqlite3
import struct
import sys
import time
import uuid
import zipfile
from contextlib import closing, contextmanager
from pathlib import Path
from ctypes import wintypes
import msvcrt

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path.insert(0, str(HERE / "deps"))
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HOME = Path(os.environ["LOCALAPPDATA"]) / "StickerBox" / "PhoneLink"
OUTPUT = APP.parent / "表情匣手机版"
CHUNK = 512 * 1024
MAX_RAW = 100 * 1024**2
MAX_PREVIEW = 4 * 1024**2
MAX_INDEX = 24 * 1024**2
FULL = "表情匣-完整图库.zip"
UPDATE = "表情匣-增量更新.zip"
FORMATS = {"png","gif","jpg","webp","bmp","avif"}

class ExportError(Exception):
    pass

class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

def _dpapi(data, protect):
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    src, out = Blob(len(data),buf), Blob()
    api = ctypes.WinDLL("crypt32", use_last_error=True)
    fn = api.CryptProtectData if protect else api.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,
                   ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):
        raise ExportError("无法使用当前 Windows 账户解锁配对资料，请在原账户运行。")
    try:
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p
        free(out.pbData)

def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode()

def _save(path,state):
    data = _dpapi(compact(state),True)
    temp = path.with_name("." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

@contextmanager
def _writer(home):
    home.mkdir(parents=True,exist_ok=True)
    with (home / "export.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as e:
            raise ExportError("另一个窗口正在打包，请稍后再试。") from e
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def _read(home):
    path = home / "link.dat"
    if not path.exists():
        alphabet="23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
        state = {"code":"".join(secrets.choice(alphabet) for _ in range(12)),
                 "salt":secrets.token_hex(16),"rev":0,"base":0,"covered":[]}
        _save(path,state)
        return state
    return json.loads(_dpapi(path.read_bytes(),False))

def status(home=HOME):
    with _writer(home):
        return _read(home)

def key(state):
    return hashlib.pbkdf2_hmac("sha256",state["code"].encode("ascii"),bytes.fromhex(state["salt"]),240000,32)

def seal(cipher, data, aad):
    nonce=os.urandom(12)
    return nonce+cipher.encrypt(nonce,data,aad)

def _query(db):
    return db.execute("""SELECT id,digest,ext,width,height,animated,bytes,note,tags,caption,star,
          source_time,is_preview,removed,removed_at FROM stickers ORDER BY id""").fetchall()

def _checked_file(base,digest,ext):
    path=base/(digest+"."+ext)
    if path.is_symlink() or path.resolve()!=path or not path.is_file():
        raise ExportError("有图片或预览缺失，已保留上一次的同步包。请在电脑版重新导入缺失图片。")
    return path

def _block(out,aes,data,aad):
    buf = seal(aes,data,aad)
    out.write(struct.pack(">I",len(buf)))
    out.write(buf)

def export(full=True, *, root=None, home=HOME, output=OUTPUT, progress=lambda cur,total:None, cancelled=lambda:False):
    root=(root or APP/"图库").resolve()
    dbfile=root/"stickers.sqlite3"
    if not dbfile.is_file():
        raise ExportError("找不到电脑图库，请将本工具放回“表情匣手机版”文件夹。")
    with _writer(home),closing(sqlite3.connect(dbfile.as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        db.execute("pragma query_only=on")
        db.row_factory=sqlite3.Row
        state=_read(home)
        if not full and not state["base"]:
            raise ExportError("先生成完整图库，再生成增量更新。")
        prefix=("SBOX1/"+state["salt"]).encode("ascii")
        aes=AESGCM(key(state))
        now=int(time.time()*1000)
        seq=max(state["rev"]+1,now)
        covered=set(state["covered"])
        active=set()
        rows,dead,media=[],[],[]
        before=_query(db)
        for r in before:
            if r["removed"]:
                if r["removed_at"] is not None:
                    expiry=(r["removed_at"]+999999)//1000000+3600000
                    if expiry>now:dead.append([r["id"],expiry])
                continue
            digest,ext=r["digest"],r["ext"]
            if not re.fullmatch("[0-9a-f]{64}",digest) or ext not in FORMATS:
                raise ExportError("图库的图片标识无效，请先检查电脑版。")
            raw=_checked_file(root/"原图",digest,ext)
            thumb=_checked_file(root/"预览",digest,"webp")
            size,psize=raw.stat().st_size,thumb.stat().st_size
            if size!=r["bytes"] or not 0<size<=MAX_RAW or not 0<psize<=MAX_PREVIEW:
                raise ExportError("图片大小异常，请在电脑版修复后重新导出。")
            if not r["width"] or not r["height"] or min(r["width"],r["height"])<1 or r["width"]*r["height"]>40000000:
                raise ExportError("图片尺寸超过手机可用范围，请先在电脑端核对原图。")
            send=full or digest not in covered
            rec={"id":r["id"],"hash":digest,"ext":ext,"bytes":size,"thumb":psize,"w":r["width"],"h":r["height"],
                 "gif":bool(r["animated"]),"preview":bool(r["is_preview"]),"star":bool(r["star"]),
                 "note":r["note"] or "","tags":r["tags"] or "","text":r["caption"] or "",
                 "time":int(r["source_time"] or 0),"send":send}
            if any(len(rec[f].encode('utf8'))>131072 for f in ("note","tags","text")):
                raise ExportError("单条备注或标签过长，请缩短后再打包。")
            active.add(digest)
            rows.append(rec)
            if send:media.append((rec,raw,thumb))
        if not rows and not state["rev"]:
            raise ExportError("电脑图库还没有表情。")
        index=compact({"format":1,"rev":seq,"created":now,"full":bool(full),
                       "base":seq if full else state["base"],"items":rows,"trash":dead})
        if len(index)>MAX_INDEX or len(rows)>50000:
            raise ExportError("图库超过本版同步包上限，未影响上次导出。")
        output.mkdir(parents=True,exist_ok=True)
        dest=output/(FULL if full else UPDATE)
        def check_dest():
            if dest.is_symlink() or dest.resolve()!=dest.absolute():
                raise ExportError("导出目录已重定向，为保护文件已停止。")
            if not dest.exists():return
            try:
                with zipfile.ZipFile(dest) as old:
                    first=old.infolist()[0]
                    if first.filename=="box" and first.file_size==len(prefix) and old.read(first)==prefix:
                        return
            except (IndexError,OSError,zipfile.BadZipFile):
                pass
            raise ExportError("目标位置有同名的其他文件，请先将它移到安全位置。")
        check_dest()
        part=output/("."+uuid.uuid4().hex+".partial")
        try:
            progress(0,len(media))
            with zipfile.ZipFile(part,"x",compression=zipfile.ZIP_STORED) as z:
                z.writestr("box",prefix)
                z.writestr("catalog",seal(aes,index,prefix+b"/catalog"))
                for count,(rec,raw,thumb) in enumerate(media,1):
                    if cancelled():raise ExportError("已取消，旧同步包保持不变。")
                    digest=rec["hash"]
                    aad=prefix+("/%d/%d/%s/"%(seq,rec["id"],digest)).encode("ascii")
                    with z.open("i/"+str(rec["id"]),"w") as out,raw.open("rb") as f:
                        data=thumb.read_bytes()
                        if len(data)!=rec["thumb"]:raise ExportError("图片预览发生变化，请重试。")
                        _block(out,aes,data,aad+b"p")
                        h=hashlib.sha256()
                        k=0
                        while buf:=f.read(CHUNK):
                            h.update(buf)
                            _block(out,aes,buf,aad+str(k).encode("ascii"))
                            k+=1
                        if h.hexdigest()!=digest:raise ExportError("图片内容校验失败，未覆盖旧同步包。")
                    if count%10==0 or count==len(media):progress(count,len(media))
            if cancelled():raise ExportError("已取消，旧同步包保持不变。")
            if before!=_query(db):
                raise ExportError("打包期间电脑图库发生变化，请等整理完成后再生成一次。")
            with part.open("r+b") as stream:
                os.fsync(stream.fileno())
            check_dest()
            # Publish a fully closed ZIP only. State advances after a successful rename.
            os.replace(part,dest)
            state.update(rev=seq,base=seq if full else state["base"],count=len(rows),changed=len(media),
                         covered=sorted(active if full else active & covered),date=now,full=full)
            _save(home/"link.dat",state)
            return {"count":len(rows),"changed":len(media),"revision":seq,"path":dest,"size":dest.stat().st_size}
        finally:
            part.unlink(missing_ok=True)
