"""Run only in a fresh process. No user library, no network and no Android SDK required."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import time
import tempfile
import uuid
import zipfile
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixtures
import pack
import receive
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def must_stop(operation):
    try:operation()
    except pack.ExportError:return
    raise AssertionError("operation should have stopped")

def return_zip(path,state,items):
    aes=AESGCM(pack.key(state))
    header=("SRET1/"+state['salt']).encode()
    batch=str(uuid.uuid4())
    rows=[dict(hash=hashlib.sha256(raw).hexdigest(),ext=ext,bytes=len(raw),
               note=f"新图 {idx}",tags="手机 本地",star=True) for idx,(ext,raw) in enumerate(items)]
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED,compresslevel=0) as z:
        z.writestr("box",header)
        data=pack.compact(dict(format=1,batch=batch,items=rows))
        z.writestr("catalog",pack.seal(aes,data,header+b"/catalog"))
        for i,(_,raw) in enumerate(items):
            aad=header+f"/{batch}/{i}/{rows[i]['hash']}/".encode()
            pieces=(pack.seal(aes,raw[n:n+pack.CHUNK],aad+str(k).encode())
                    for k,n in enumerate(range(0,len(raw),pack.CHUNK)))
            z.writestr(f"i/{i}",b"".join(pieces))
        z.writestr('done',pack.seal(aes,batch.encode(),header+b"/done"))
    return rows

def run(folder):
    root=folder/"图库"
    home=folder/"home"
    output=folder/"send"
    assert not root.exists() and not home.exists()
    os.environ["STICKER_BOX_DIR"]=str(root)
    sys.path.insert(0,str(pack.APP))
    import library
    assert library.ROOT==root and root.parent==folder
    library.setup()
    kw=dict(root=root,home=home)
    export=dict(**kw,output=output)
    state=pack.status(home)
    photos=[fixtures.picture(i,large=i==5)[:2] for i in (1,2,5,6,7)]
    with closing(library.connect()) as db:
        for ext,raw in photos[:2]:
            assert library.add(db,raw)=="added"
        db.execute("UPDATE stickers SET note='保留原备注',star=0,is_preview=1 WHERE id=1")
        db.execute("UPDATE stickers SET removed=1,removed_at=? WHERE id=2",(time.time_ns(),))
        db.commit()
    before=pack.export(True,**export)
    assert fixtures.verify(before["path"],state,root)==(1,1)
    must_stop(lambda: pack.export(True,**export,cancelled=lambda:True))
    assert before["revision"]==pack.status(home)["rev"]
    other=folder/"other"
    other.mkdir()
    (other/pack.FULL).write_bytes(b"unrelated")
    must_stop(lambda: pack.export(True,**kw,output=other))
    assert (other/pack.FULL).read_bytes()==b"unrelated"
    source=folder/"phone.zip"
    rows=return_zip(source,state,photos)
    plan=receive.review(source,**kw)
    assert (len(plan.wanted),plan.duplicate,plan.trashed)==(3,1,1)
    must_stop(lambda:receive.review(source,root=root,home=folder/"wrong"))
    must_stop(lambda:receive.review(source,**kw,cancelled=lambda:True))
    must_stop(lambda:receive.apply(plan,**kw,cancelled=lambda:True))
    backup=folder/"old.zip"
    shutil.copy2(source,backup)
    with zipfile.ZipFile(backup) as original,zipfile.ZipFile(source,"w") as bad:
        for name in original.namelist():
            raw=original.read(name)
            if name=="i/4":raw=raw[:-1]+bytes([raw[-1]^1])
            bad.writestr(name,raw)
    must_stop(lambda:receive.review(source,**kw))
    must_stop(lambda:receive.apply(plan,**kw))
    return_zip(source,state,photos[:3])
    must_stop(lambda:receive.apply(plan,**kw))
    shutil.copy2(backup,source)
    with closing(library.connect()) as db:
        assert db.execute("SELECT COUNT(*) FROM stickers").fetchone()[0]==2
        # An unrelated desktop import happens between review and confirmation.
        assert library.add(db,photos[-1][1])=='added'
    applied=receive.apply(plan,**kw)
    assert applied==dict(added=2,skipped=1,failed=0,cancelled=False),applied
    with closing(library.connect()) as db:
        data=db.execute('select * from stickers order by id').fetchall()
        assert len(data)==5
        assert data[0]["note"]=="保留原备注" and data[0]["star"]==0 and data[0]["is_preview"]==1
        assert data[1]["removed"]==1
        assert data[2]["note"]==""
        assert data[3]["note"]=="新图 2" and data[3]["tags"]=="手机 本地"
        assert data[4]["star"]==1 and data[4]["animated"]==1
        assert library.original(data[4]).read_bytes()==photos[3][1]
    repeat=receive.review(source,**kw)
    assert not repeat.wanted and repeat.trashed==1 and repeat.duplicate==4
    incremental=pack.export(False,**export)
    assert fixtures.verify(incremental["path"],state,root)==(4,3)
    def edit_during_export(n,total):
        if n:return
        with closing(library.connect()) as db:
            db.execute("UPDATE stickers SET note='导出时有变化' WHERE id=1")
            db.commit()
    must_stop(lambda:pack.export(False,**export,progress=edit_during_export))
    assert pack.status(home)['rev']==incremental['revision']
    assert not list(output.glob("*.partial"))
    print("PASS desktop export, cancellation, file conflict, authentication, package substitution, concurrent change, duplicates, trash and return trip")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as work:run(Path(work).resolve())
