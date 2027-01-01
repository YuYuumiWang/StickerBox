package cn.stickerbox.probe;
import android.content.*;
import android.net.Uri;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.os.ParcelFileDescriptor;
import java.io.*;

public final class Sample extends ContentProvider {
    public boolean onCreate(){return true;}
    public String getType(Uri u){return "image/png";}
    public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!mode.equals("r")||!"/photo.png".equals(uri.getPath()))throw new FileNotFoundException();
        File file=new File(getContext().getCacheDir(),"sample.png");
        try(FileOutputStream out=new FileOutputStream(file)){
            Bitmap b=Bitmap.createBitmap(181,117,Bitmap.Config.ARGB_8888);
            b.eraseColor(0x7f8f71ed);b.compress(Bitmap.CompressFormat.PNG,100,out);b.recycle();
            return ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY);
        }catch(IOException e){throw new FileNotFoundException();}
    }
    public Cursor query(Uri uri,String[] p,String s,String[] a,String o){return null;}
    public Uri insert(Uri uri,ContentValues v){throw new UnsupportedOperationException();}
    public int delete(Uri uri,String s,String[] a){throw new UnsupportedOperationException();}
    public int update(Uri uri,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
