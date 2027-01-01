package cn.stickerbox.mobile;

import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import java.io.File;
import java.io.IOException;
import java.util.*;
import java.util.regex.Pattern;

/** Writes are serialized on Box.io. File ownership is determined solely by the local catalogue. */
final class Catalog extends SQLiteOpenHelper {
    static final long HOUR=3600000L;
    static final Pattern HASH=Pattern.compile("[0-9a-f]{64}");
    static final Pattern EXT=Pattern.compile("png|jpg|webp|gif|bmp|avif");
    static final Pattern FILE=Pattern.compile("[0-9a-f]{64}\\.(png|jpg|webp|gif|bmp|avif)");
    static final String COLS="hash,ext,pc,bytes,w,h,stamp,gif,preview,note,tags,caption,star,own_note,own_tags,own_star,uses,used,local_until,remote_until,mine";
    final File originals,thumbs,staging;
    final Context app;
    final JobScheduler jobs;
    Catalog(Context app) {
        super(app,"library.db",null,1);
        this.app=app;
        originals=new File(app.getFilesDir(),"originals");
        thumbs=new File(app.getFilesDir(),"thumbs");
        staging=new File(app.getFilesDir(),"incoming");
        originals.mkdirs();thumbs.mkdirs();staging.mkdirs();
        jobs=app.getSystemService(JobScheduler.class);
        setWriteAheadLoggingEnabled(true);
    }
    @Override public void onCreate(SQLiteDatabase db){
        db.execSQL("CREATE TABLE images(hash TEXT PRIMARY KEY NOT NULL,ext TEXT NOT NULL,pc INTEGER NOT NULL,bytes INTEGER NOT NULL,w INTEGER,h INTEGER,stamp INTEGER,gif INTEGER,preview INTEGER,note TEXT,tags TEXT,caption TEXT,star INTEGER,own_note TEXT,own_tags TEXT,own_star INTEGER,uses INTEGER,used INTEGER,local_until INTEGER,remote_until INTEGER,mine INTEGER)");
        db.execSQL("CREATE UNIQUE INDEX by_pc ON images(pc) WHERE pc>0");
        db.execSQL("CREATE TABLE muted(pc INTEGER PRIMARY KEY)");
        db.execSQL("CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)");
    }
    @Override public void onUpgrade(SQLiteDatabase db,int from,int to){throw new IllegalStateException("请更新表情匣");}
    File file(Item i){return new File(originals,i.filename());}
    File thumb(Item i){return new File(thumbs,i.hash+".webp");}
    boolean stored(Item i){return file(i).length()==i.bytes && thumb(i).length()>0;}
    ArrayList<Item> list(){
        ArrayList<Item> items=new ArrayList<>();
        try(Cursor c=getReadableDatabase().rawQuery("SELECT "+COLS+" FROM images ORDER BY stamp DESC,pc DESC,rowid DESC",null)){
            while(c.moveToNext())items.add(Item.read(c));
        }
        return items;
    }
    Item find(String hash){
        try(Cursor c=getReadableDatabase().rawQuery("SELECT "+COLS+" FROM images WHERE hash=?",new String[]{hash})){
            return c.moveToFirst()?Item.read(c):null;
        }
    }
    String get(String k,String fallback){
        try(Cursor c=getReadableDatabase().rawQuery("SELECT value FROM settings WHERE key=?",new String[]{k})){
            return c.moveToFirst()?c.getString(0):fallback;
        }
    }
    long number(String k){return Long.parseLong(get(k,"0"));}
    void set(String k,Object value){
        getWritableDatabase().execSQL("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",new Object[]{k,String.valueOf(value)});
    }
    Set<Long> muted(){
        Set<Long> ids=new HashSet<>();
        try(Cursor c=getReadableDatabase().rawQuery("SELECT pc FROM muted",null)){
            while(c.moveToNext())ids.add(c.getLong(0));
        }
        return ids;
    }
    void used(String hash){
        getWritableDatabase().execSQL("UPDATE images SET used=?,uses=uses+1 WHERE hash=? AND local_until=0 AND remote_until=0",
                new Object[]{System.currentTimeMillis(),hash});
    }
    void star(String hash,boolean state){
        getWritableDatabase().execSQL("UPDATE images SET own_star=? WHERE hash=? AND local_until=0 AND remote_until=0",
                new Object[]{state?1:0,hash});
    }
    void edit(Item item,String note,String tags){
        ContentValues v=new ContentValues();
        v.put("own_note",note.equals(item.note)?null:note);
        v.put("own_tags",tags.equals(item.tags)?null:tags);
        getWritableDatabase().update("images",v,"hash=? AND local_until=0 AND remote_until=0",new String[]{item.hash});
    }
    boolean trash(String hash,boolean delete){
        long now=System.currentTimeMillis();
        ContentValues v=new ContentValues();v.put("local_until",delete?now+HOUR:0);
        boolean ok=getWritableDatabase().update("images",v,
                "hash=? AND remote_until=0 AND "+(delete?"local_until=0":"local_until>"+now),new String[]{hash})==1;
        schedule();
        return ok;
    }
    void schedule(){
        long next;
        try(Cursor c=getReadableDatabase().rawQuery("SELECT min(deadline) FROM (SELECT local_until AS deadline FROM images WHERE local_until>0 UNION ALL SELECT remote_until FROM images WHERE remote_until>0)",null)){
            next=c.moveToFirst()?c.getLong(0):0;
        }
        if(jobs==null)return;
        try {
            if(next==0) jobs.cancel(750);
            else {
                long delay=Math.max(1000,next-System.currentTimeMillis());
                JobInfo job=new JobInfo.Builder(750,new ComponentName(app,ExpiryJob.class))
                        .setMinimumLatency(delay).setOverrideDeadline(delay+30000).build();
                jobs.schedule(job);
            }
        }catch(RuntimeException ignored){ /* Foreground startup and timers also enforce deadlines. */ }
    }
    int purge(){
        long now=System.currentTimeMillis();
        String[] times={String.valueOf(now),String.valueOf(now)};
        SQLiteDatabase db=getWritableDatabase();
        int n;
        db.beginTransaction();
        try{
            db.execSQL("INSERT OR IGNORE INTO muted SELECT pc FROM images WHERE pc>0 AND local_until>0 AND local_until<=?",new Object[]{now});
            n=db.delete("images","(local_until>0 AND local_until<=?) OR (remote_until>0 AND remote_until<=?)",times);
            db.setTransactionSuccessful();
        }finally{db.endTransaction();}
        if(n>0){sweep();schedule();}
        return n;
    }
    void sweep(){
        // Never traverse external storage or a supplied archive path.
        HashSet<String> keep=new HashSet<>();
        try(Cursor c=getReadableDatabase().rawQuery("SELECT hash FROM images",null)){
            while(c.moveToNext())keep.add(c.getString(0));
        }
        for(File folder:new File[]{originals,thumbs}){
            File[] entries=folder.listFiles();
            if(entries==null)continue;
            for(File f:entries){
                String name=f.getName();
                if(FILE.matcher(name).matches()&&!keep.contains(name.substring(0,64)))f.delete();
            }
        }
        File[] temporary=staging.listFiles();
        if(temporary!=null)for(File f:temporary)if(f.isFile()&&f.getName().endsWith(".part"))f.delete();
    }
    static void promote(File source,File target)throws IOException{
        if(!source.renameTo(target))throw new IOException("保存图片失败，请检查手机剩余空间。");
    }
    void putLocal(Item item){
        SQLiteDatabase db=getWritableDatabase();
        if(db.insertWithOnConflict("images",null,item.values(),SQLiteDatabase.CONFLICT_IGNORE)==-1)
            db.execSQL("UPDATE images SET mine=1 WHERE hash=? AND local_until=0 AND remote_until=0",new Object[]{item.hash});
    }
    void reconcile(Transfer.Plan plan,boolean reset,String wrapped)throws Exception{
        SQLiteDatabase db=getWritableDatabase();
        long now=System.currentTimeMillis();
        if(plan.rev<number("rev"))throw new IOException("此更新包早于手机图库。");
        ArrayList<Item> existing=list();
        Map<String,Item> same=new HashMap<>();
        Map<Long,Item> byId=new HashMap<>();
        for(Item old:existing){
            same.put(old.hash,old);
            if(old.pc>0)byId.put(old.pc,old);
        }
        Set<Long> skip=reset?Collections.emptySet():muted();
        db.beginTransaction();
        try{
            if(reset)db.delete("muted",null,null);
            // Independent phone imports survive even if the desktop stops publishing them.
            // pc=0 means a new phone import. A previously shared copy must not be
            // offered for import again if its PC entry is removed at a later date.
            db.execSQL("UPDATE images SET pc=-1,remote_until=0 WHERE mine=1 AND pc>0");
            db.execSQL("DELETE FROM images WHERE pc>0");
            for(Item i:plan.rows){
                if(skip.contains(i.pc))continue;
                Item old=same.get(i.hash);
                i.inherit(old==null?byId.get(i.pc):old,old!=null);
                if(!stored(i))throw new IOException("缺少部分原图，请改用电脑生成的完整图库。");
                db.delete("images","hash=?",new String[]{i.hash});
                db.insertOrThrow("images",null,i.values());
            }
            for(Map.Entry<Long,Long> t:plan.dead.entrySet()){
                Item old=byId.get(t.getKey());
                if(old==null||old.mine||t.getValue()<=now||plan.hashes.contains(old.hash)||skip.contains(old.pc))continue;
                old.remoteUntil=t.getValue();
                db.insertOrThrow("images",null,old.values());
            }
            set("identity",plan.header);
            set("rev",plan.rev);
            set("base",plan.base);
            set("last",now);
            set("created",plan.created);
            set("wrapped",wrapped);
            set("count",plan.rows.size());
            db.setTransactionSuccessful();
        }finally{db.endTransaction();}
        schedule();
    }
}
