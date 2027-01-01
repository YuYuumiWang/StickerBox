"""Private-data-free end-to-end fixture. Run with the desktop runtime and an empty output folder."""
import io,sys,time,sqlite3,hashlib,zipfile,struct
from pathlib import Path
from contextlib import closing
from PIL import Image,ImageDraw,ImageFont
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"desktop"))
import pack
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import json
from tempfile import TemporaryDirectory

COLORS=["#FEDC9F","#F7C1CC","#B0E5D9","#C5C2FA","#BDD8FC","#FED5BB"]
NAMES=["好耶！","我来啦","下班了","让我想想","要抱抱","等一等","今天也要加油","有点困了","收到","好吃","晚安啦","出发！"]
def picture(n,large=False):
    def face(k):
        size=300
        im=Image.new("RGBA",(size,size),(43,213,68,0))
        d=ImageDraw.Draw(im);c=COLORS[n%len(COLORS)];ink='#473353'
        for cx in [90,210]:
            if n%3==1:d.ellipse((cx-29,6,cx+29,111),fill=c,outline=ink,width=7)
            else:d.ellipse((cx-44,35,cx+44,128),fill=c,outline=ink,width=7)
        d.rounded_rectangle((32,62,268,246),radius=88,fill=c,outline=ink,width=7)
        for cx in [105,195]:
            d.ellipse((cx-36,151,cx-2,169),fill="#f39c9b")
            if k==1 or n%4==1:d.arc((cx-12,126,cx+13,155),180,360,fill=ink,width=7)
            else:d.ellipse((cx-7,128,cx+7,150),fill=ink)
        if n%4==0:d.ellipse((132,152,168,180),fill="#F28F90",outline=ink,width=5)
        else:d.arc((132,148,168,176),10,170,fill=ink,width=6)
        if n%3==0:d.polygon([(230,14),(238,32),(255,42),(238,52),(230,73),(222,52),(204,42),(222,32)],fill="#FFBA30")
        if n%3==1:d.ellipse((191,151,211,182),fill="#83BAF5")
        d.text((150,218),str(n),font=ImageFont.load_default(size=20),fill=ink,anchor='mm')
        return im
    img=face(0)
    buf=io.BytesIO()
    fmt='png'
    if n%6==0:
        img.save(buf,'GIF',save_all=True,append_images=[face(1)],loop=0,duration=[460,320],disposal=2)
        fmt='gif'
    elif large:
        img=Image.effect_noise((850,850),32).convert('RGB')
        img.save(buf,'PNG')
    elif n%5==2:
        white=Image.new('RGB',img.size,'white')
        white.paste(img,mask=img.getchannel('A'))
        img=white
        img.save(buf,'JPEG',quality=90)
        fmt='jpg'
    else:img.save(buf,'PNG')
    data=buf.getvalue()
    small=io.BytesIO();img.thumbnail((400,400));img.save(small,'WEBP',quality=85)
    return fmt,data,small.getvalue()

def prepare(root):
    root.mkdir(exist_ok=False)
    for style in ['原图','预览']:(root/style).mkdir()
    db=sqlite3.connect(root/"stickers.sqlite3")
    db.execute("""CREATE TABLE stickers (id INTEGER PRIMARY KEY AUTOINCREMENT,digest TEXT UNIQUE,ext TEXT,width INTEGER,height INTEGER,animated INTEGER,bytes INTEGER,note TEXT,tags TEXT,caption TEXT,star INTEGER,source_time INTEGER,is_preview INTEGER,removed INTEGER,removed_at INTEGER)""")
    return db

def add(root,db,n,large=False):
    ext,data,small=picture(n,large)
    sha=hashlib.sha256(data).hexdigest()
    (root/"原图"/(sha+"."+ext)).write_bytes(data)
    (root/"预览"/(sha+".webp")).write_bytes(small)
    with Image.open(io.BytesIO(data)) as im:w,h=im.size
    db.execute("INSERT INTO stickers VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,0,NULL)",(n,sha,ext,w,h,int(ext=='gif'),len(data),NAMES[n%len(NAMES)] if n%17 else "","开心 测试 QA"+str(n),"QA"+str(n),int(n%7==0),1700000000+n,int(n%13==0)))

def verify(file,state,source):
    aes=AESGCM(pack.key(state))
    with zipfile.ZipFile(file) as z:
        prefix=z.read("box")
        index=z.read("catalog")
        manifest=json.loads(aes.decrypt(index[:12],index[12:],prefix+b"/catalog"))
        hashes=set()
        check=0
        for r in manifest['items']:
            sha=r['hash'];assert sha not in hashes;hashes.add(sha)
            if not r["send"]:continue
            aad=prefix+("/%d/%d/%s/"%(manifest["rev"],r["id"],sha)).encode("ascii")
            def block(entry,suffix):
                size,=struct.unpack(">I",entry.read(4));data=entry.read(size)
                assert len(data)==size
                return aes.decrypt(data[:12],data[12:],aad+suffix)
            with z.open("i/"+str(r["id"])) as entry:
                assert block(entry,b'p')==(source/'预览'/(sha+'.webp')).read_bytes()
                hasher=hashlib.sha256()
                for n in range((r['bytes']+pack.CHUNK-1)//pack.CHUNK):
                    hasher.update(block(entry,str(n).encode('ascii')))
                assert not entry.read(1)
                assert hasher.hexdigest()==sha
                assert hashlib.sha256((source/'原图'/(sha+'.'+r['ext'])).read_bytes()).hexdigest()==sha
                check+=1
        return len(hashes),check

def create(output,count):
    test=output/'_sandbox';test.mkdir(parents=True,exist_ok=False)
    state=pack.status(test)
    state['code']="TEST2345TEST"
    pack._save(test/'link.dat',state)
    root=test/'图库'
    with closing(prepare(root)) as db:
        for n in range(1,count+1):add(root,db,n,n==5)
        db.commit()
        def emit(name,full,expected):
            result=pack.export(full,root=root,home=test,output=output/name)
            assert result['changed']==expected,(result['changed'],expected)
            assert verify(result['path'],state,root)==(result['count'],expected)
            print("verified",name,result['count'],expected,result['size'],flush=True)
            return result['path']
        base=emit('base',True,count)
        # A changed entry that still has good ZIP CRC tests GCM and rollback at the very last image.
        with zipfile.ZipFile(base) as original,zipfile.ZipFile(output/'bad-body.zip','w',zipfile.ZIP_STORED) as bad:
            for entry in original.namelist():
                data=original.read(entry)
                if entry=='i/'+str(count):data=data[:-1]+bytes([data[-1]^1])
                bad.writestr(entry,data)
        (output/'partial.zip').write_bytes(base.read_bytes()[:-25800])
        db.execute("UPDATE stickers SET note='已在电脑编辑',star=1 WHERE id=1")
        db.commit()
        emit('notes',False,0)
        db.execute("UPDATE stickers SET removed=1,removed_at=? WHERE id=2",(time.time_ns(),))
        add(root,db,count+1)
        db.commit()
        emit('delta1',False,1)
        db.execute("UPDATE stickers SET removed=0,removed_at=NULL WHERE id=2")
        db.execute("DELETE FROM stickers WHERE id=3")
        add(root,db,count+2)
        db.commit()
        emit('delta2',False,3)
        emit('rebase',True,count+1)
        assert pack.status(test)['code']==state['code']
        data=(root/"原图"/db.execute("select digest||'.'||ext from stickers where id=1").fetchone()[0]).read_bytes()
        (output/'duplicate.png').write_bytes(data)
        (output/'local.png').write_bytes(picture(88891)[1])
        (output/'local.gif').write_bytes(picture(88890)[1])
        (output/'local.jpg').write_bytes(picture(88892)[1])
        print('PASS',flush=True)
if __name__=="__main__":
    if len(sys.argv)>1:create(Path(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 36)
    else:
        with TemporaryDirectory() as folder:create(Path(folder),36)
