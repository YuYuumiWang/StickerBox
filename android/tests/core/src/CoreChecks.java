package cn.stickerbox.mobile;
import android.app.Activity;
import android.app.job.JobInfo;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.widget.TextView;
import java.io.*;
import java.nio.file.Files;
import java.util.*;
import cn.stickerbox.coretests.R;

/** Runs only as a separate, disposable application. Uses fixtures generated on the PC. */
public final class CoreChecks extends Activity {
    private static final String AUTH="cn.stickerbox.coretests.fixture";
    private static final Transfer.Progress OK=(i,n)->{};
    static void check(boolean result,String step) throws Exception {
        if(!result)throw new AssertionError(step);
    }
    public static final class Fixture extends ContentProvider {
        public boolean onCreate(){return true;}
        public String getType(Uri u){return "application/zip";}
        public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException {
            String name=uri.getLastPathSegment();
            if(!mode.equals("r")||!Arrays.asList("base","bad","partial","delta","notes","older").contains(name))
                throw new FileNotFoundException();
            return ParcelFileDescriptor.open(new File(getContext().getCacheDir(),name),ParcelFileDescriptor.MODE_READ_ONLY);
        }
        public Cursor query(Uri u,String[] p,String s,String[] a,String o){return null;}
        public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
        public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
        public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
    }
    private Uri fixture(int raw,String name)throws Exception{
        File file=new File(getCacheDir(),name);
        try(InputStream in=getResources().openRawResource(raw);OutputStream out=new FileOutputStream(file)){
            byte[] bytes=new byte[64000];int n;
            while((n=in.read(bytes))>0)out.write(bytes,0,n);
        }
        return Uri.parse("content://"+AUTH+"/"+name);
    }
    private static Item item(Catalog db,long id){
        for(Item i:db.list())if(i.pc==id)return i;
        return null;
    }
    void checkDraws(List<Item> all)throws Exception{
        Random rng=new Random(37);
        check(Item.draw(Collections.emptyList(),rng).isEmpty(),"empty library");
        ArrayList<Item> few=new ArrayList<>();
        for(int n=0;n<6;n++){
            Item row=new Item();row.hash="item-"+n;few.add(row);
        }
        few.get(0).remoteUntil=System.currentTimeMillis()+10000;
        few.get(2).localUntil=1;
        check(new HashSet<>(Item.draw(few,rng)).equals(new HashSet<>(Arrays.asList(
                "item-1","item-3","item-4","item-5"))),"small set, both kinds of trash excluded");
        List<Item> original=new ArrayList<>(all);
        Set<String> expected=new HashSet<>(),seen=new HashSet<>();
        for(Item i:all)if(!i.trashed())expected.add(i.hash);
        for(int n=0;n<250;n++){
            List<String> batch=Item.draw(all,rng);
            check(batch.size()==6&&new HashSet<>(batch).size()==6,"six different cards");
            seen.addAll(batch);
        }
        check(expected.equals(seen)&&original.equals(all),"all eligible cards, stable gallery order");
    }
    void runChecks(Catalog db)throws Exception{
        check("cn.stickerbox.coretests".equals(getPackageName()),"isolated package");
        check(db.list().isEmpty(),"test needs a fresh test package");
        Uri base=fixture(R.raw.base,"base"),tampered=fixture(R.raw.tampered,"bad"),
            partial=fixture(R.raw.partial,"partial"),notes=fixture(R.raw.notes,"notes"),delta=fixture(R.raw.delta,"delta");
        check(Catalog.HOUR==3600000L,"one hour");
        String dummy="TEST2345TEST";
        try{Transfer.inspect(db,base,"AAAABBBBCCCC");throw new AssertionError("wrong code accepted");}
        catch(IOException expected){}
        for(Uri uri:new Uri[]{tampered,partial,base}){
            try{
                Transfer.Plan p=Transfer.inspect(db,uri,dummy);
                Transfer.install(db,p,false,(n,max)->{if(uri==base&&n>2)throw new IOException("cancel");});
                throw new AssertionError("damaged file or cancellation accepted");
            }catch(Exception expected){}
            check(db.list().isEmpty()&&db.number("rev")==0,"rollback");
            check(db.originals.list().length==0&&db.thumbs.list().length==0&&db.staging.list().length==0,"clean rollback");
        }
        Transfer.Plan full=Transfer.inspect(db,base,dummy);
        int count=full.rows.size();
        Transfer.install(db,full,false,OK);
        check(db.list().size()==count,"initial load");
        Item first=item(db,1);
        byte[] backup=Files.readAllBytes(db.file(first).toPath());
        byte[] damaged=backup.clone();damaged[damaged.length/2]^=1;
        Files.write(db.file(first).toPath(),damaged);
        Files.write(db.thumb(first).toPath(),new byte[]{1,2,3});
        Transfer.install(db,Transfer.inspect(db,base,null),false,OK);
        check(Arrays.equals(backup,Files.readAllBytes(db.file(first).toPath()))&&db.thumb(first).length()>3,"repair");
        db.star(first.hash,true);db.edit(first,"本地","保留");db.used(first.hash);
        long before=System.currentTimeMillis();
        check(db.trash(first.hash,true),"first removal");
        Item removed=db.find(first.hash);
        checkDraws(db.list());
        check(removed.localUntil>=before+Catalog.HOUR&&removed.localUntil<=System.currentTimeMillis()+Catalog.HOUR,"deadline");
        check(!db.trash(first.hash,true),"no second removal");
        check(db.jobs.getPendingJob(750)!=null,"schedule");
        check(db.trash(first.hash,false)&&!db.find(first.hash).trashed(),"restore");
        check(db.find(first.hash).uses==1&&db.find(first.hash).title().equals("本地"),"preserve state");
        check(db.trash(first.hash,true),"second removal");
        // Only the fixture's database timestamp is moved. The device clock and production code stay unchanged.
        db.getWritableDatabase().execSQL("UPDATE images SET local_until=? WHERE hash=?",new Object[]{System.currentTimeMillis()-1,first.hash});
        check(!db.trash(first.hash,false),"late restore rejected");
        check(db.purge()==1&&db.find(first.hash)==null,"expired row");
        check(!db.file(first).exists()&&!db.thumb(first).exists()&&db.muted().contains(1L),"expired files");
        Transfer.install(db,Transfer.inspect(db,base,null),false,OK);
        check(item(db,1)==null,"full respects local removal");
        Transfer.install(db,Transfer.inspect(db,base,null),true,OK);
        check(item(db,1)!=null&&db.muted().isEmpty(),"manual receive again");
        Transfer.install(db,Transfer.inspect(db,notes,null),false,OK);
        check(item(db,1).title().equals("已在电脑编辑"),"metadata delta");
        long revision=db.number("rev");
        try{Transfer.inspect(db,base,null);throw new AssertionError("rollback accepted");}
        catch(IOException expected){check(Transfer.OLD.equals(expected.getMessage()),"old package");}
        try{
            Transfer.install(db,Transfer.inspect(db,delta,null),false,(n,max)->{if(n==max)throw new IOException("cancel");});
            throw new AssertionError("late cancel ignored");
        }catch(IOException expected){}
        check(db.number("rev")==revision&&db.list().size()==count&&db.originals.list().length==count,"cancel preserves existing library");
        Transfer.install(db,Transfer.inspect(db,delta,null),false,OK);
        check(db.list().size()==count+1&&item(db,3)==null&&item(db,2)!=null,"skipped delta");
    }
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        TextView output=new TextView(this);setContentView(output);
        Box app=(Box)getApplication();
        app.io.execute(()->{
            try{runChecks(app.db);report(output,"PASS random draws, authentication, rollback, repair, deadlines, reimport, deltas");}
            catch(Throwable t){report(output,"FAIL "+t+" "+android.util.Log.getStackTraceString(t));}
        });
    }
    void report(TextView v,String message){
        android.util.Log.i("StickerBoxQA",message);
        runOnUiThread(()->v.setText(message));
    }
}
