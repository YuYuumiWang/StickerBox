"""Authenticated phone-to-PC imports. Review is read-only, insertion requires a reviewed plan."""
from __future__ import annotations
from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import zipfile

import pack
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BAD="手机新增包不完整或校验失败，请在手机上重新导出并传输。"

@dataclass(frozen=True)
class Review:
    path: Path
    root: Path
    fingerprint: bytes
    wanted: frozenset
    total: int
    duplicate: int
    trashed: int
    size: int

def _check(value):
    if not value:raise pack.ExportError(BAD)

def _open(aes,raw,aad):
    _check(len(raw)>=28)
    return aes.decrypt(raw[:12],raw[12:],aad)

def _small(z,name,limit):
    entry=z.getinfo(name)
    _check(0<entry.file_size<=limit)
    with z.open(entry) as f:
        data=f.read(limit+1)
        _check(len(data)==entry.file_size)
        return data

@contextmanager
def _read_file(path,state):
    header=("SRET1/"+state["salt"]).encode("ascii")
    try:
        with zipfile.ZipFile(path,"r") as z:
            if _small(z,"box",64)!=header:
                raise pack.ExportError("请选用与这台电脑配对的手机导出的“手机新增”包。")
            aes=AESGCM(pack.key(state))
            index=_small(z,"catalog",pack.MAX_INDEX+28)
            manifest=json.loads(_open(aes,index,header+b"/catalog"))
            batch=manifest["batch"]
            rows=manifest["items"]
            _check(manifest["format"]==1 and isinstance(batch,str) and re.fullmatch("[0-9a-f-]{36}",batch))
            _check(isinstance(rows,list) and 1<=len(rows)<=50000)
            _check(z.namelist()==["box","catalog"]+[f"i/{n}" for n in range(len(rows))]+["done"])
            _check(_open(aes,_small(z,"done",64),header+b"/done")==batch.encode("ascii"))
            hashes=set()
            for n,r in enumerate(rows):
                digest=r["hash"]
                _check(re.fullmatch("[0-9a-f]{64}",digest) and digest not in hashes)
                hashes.add(digest)
                _check(r["ext"] in pack.FORMATS and type(r["bytes"]) is int and 0<r["bytes"]<=pack.MAX_RAW)
                _check(all(isinstance(r[f],str) and len(r[f].encode())<=131072 for f in ("note","tags")))
                _check(type(r["star"]) is bool)
                chunks=(r["bytes"]+pack.CHUNK-1)//pack.CHUNK
                _check(z.getinfo("i/"+str(n)).file_size==r["bytes"]+28*chunks)
            def original(n,collect=False):
                r=rows[n]
                aad=header+f"/{batch}/{n}/{r['hash']}/".encode()
                size=r["bytes"]
                result=io.BytesIO() if collect else None
                digest=hashlib.sha256()
                with z.open("i/"+str(n)) as stream:
                    for k,offset in enumerate(range(0,size,pack.CHUNK)):
                        count=min(pack.CHUNK,size-offset)
                        data=stream.read(count+28)
                        _check(len(data)==count+28)
                        raw=_open(aes,data,aad+str(k).encode())
                        digest.update(raw)
                        if result is not None:result.write(raw)
                    _check(not stream.read(1) and digest.hexdigest()==r["hash"])
                return result.getvalue() if result is not None else None
            yield rows,hashlib.sha256(index).digest(),original
    except (InvalidTag,zipfile.BadZipFile,KeyError,ValueError,TypeError,UnicodeError,EOFError,RuntimeError) as exc:
        raise pack.ExportError(BAD) from exc

def review(path,*,home=pack.HOME,root=None,progress=lambda *_:None,cancelled=lambda:False):
    path=Path(path).resolve()
    root=(root or pack.APP/"图库").resolve()
    dbfile=root/"stickers.sqlite3"
    if not dbfile.is_file():raise pack.ExportError("找不到电脑版图库。")
    state=pack.status(home)
    with _read_file(path,state) as (rows,fingerprint,original):
        for n in range(len(rows)):
            if cancelled():raise pack.ExportError("已取消检查，电脑图库保持不变。")
            original(n)
            if n%10==0 or n+1==len(rows):progress(n+1,len(rows))
        with closing(sqlite3.connect(dbfile.as_uri()+"?mode=ro",uri=True,timeout=4)) as db:
            seen=dict(db.execute("SELECT digest,removed FROM stickers"))
        wanted=frozenset(r["hash"] for r in rows if r["hash"] not in seen)
        trash=sum(bool(seen.get(r["hash"])) for r in rows)
        size=sum(r["bytes"] for r in rows if r["hash"] in wanted)
        return Review(path,root,fingerprint,wanted,len(rows),len(rows)-len(wanted)-trash,trash,size)

class _Batch(sqlite3.Connection):
    """Keep library.add and the new entry's initial metadata in one caller-owned transaction."""
    def __enter__(self):return self
    def __exit__(self,kind,value,tb):return False

def _library(root):
    sys.path.insert(0,str(pack.APP))
    os.environ["STICKER_BOX_DIR"]=str(root)
    import library
    if library.ROOT!=root or not library.DB.is_file():
        raise pack.ExportError("电脑版图库位置已变化，请重新打开助手。")
    return library

def apply(plan,*,home=pack.HOME,root=None,progress=lambda *_:None,cancelled=lambda:False):
    root=(root or pack.APP/"图库").resolve()
    if not isinstance(plan,Review) or root!=plan.root:raise pack.ExportError("请重新检查手机新增包。")
    added=skipped=failed=0
    lib=_library(root)
    with pack._writer(home),_read_file(plan.path,pack._read(home)) as (rows,fingerprint,original):
        if plan.fingerprint!=fingerprint:raise pack.ExportError("选择的手机新增包已变化，请重新检查。")
        # Validate again before making any changes, including changes to the body after review.
        for n in range(len(rows)):
            if cancelled():raise pack.ExportError("已取消，电脑图库保持不变。")
            original(n)
        with closing(sqlite3.connect(lib.DB.as_uri()+"?mode=rw",uri=True,timeout=8,factory=_Batch)) as db:
            db.row_factory=sqlite3.Row
            for n,r in enumerate(rows):
                if cancelled():break
                digest=r["hash"]
                if digest not in plan.wanted:continue
                raw=original(n,True)
                try:
                    db.execute("BEGIN IMMEDIATE")
                    if db.execute("SELECT 1 FROM stickers WHERE digest=?",(digest,)).fetchone():
                        db.rollback();skipped+=1
                    else:
                        media={"digest":digest,"ext":r["ext"]}
                        paths=(lib.original(media),lib.preview(media))
                        if any(p.is_symlink() or p.resolve()!=p.absolute() or p.with_suffix(p.suffix+".part").exists() or p.with_suffix(p.suffix+".part").is_symlink() for p in paths):
                            raise OSError("unsafe or busy output")
                        with lib.Image.open(io.BytesIO(raw)) as image:
                            if lib.FORMATS.get(image.format)!=r["ext"]:raise ValueError("unexpected format")
                        if lib.add(db,raw)!="added":raise ValueError("not added")
                        name="手机表情-"+digest[:12]+"."+r["ext"]
                        db.execute("UPDATE stickers SET name=?,note=?,tags=?,star=? WHERE digest=? AND removed=0",
                                   (name,r["note"],r["tags"],int(r["star"]),digest))
                        db.commit();added+=1
                except (ValueError,OSError,sqlite3.Error,lib.Image.DecompressionBombError):
                    db.rollback();failed+=1
                finally:
                    del raw
                count=added+skipped+failed
                if count%5==0 or count==len(plan.wanted):progress(count,len(plan.wanted))
    return dict(added=added,skipped=skipped,failed=failed,cancelled=cancelled())
