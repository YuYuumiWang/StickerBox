package cn.stickerbox.mobile;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

/** A caller only gets the specific URI selected for Android sharing. No file paths or writes. */
public final class OriginalProvider extends ContentProvider {
    static final String AUTHORITY="cn.stickerbox.mobile.originals";
    static Uri uri(Item i){return new Uri.Builder().scheme("content").authority(AUTHORITY).appendPath(i.filename()).build();}
    @Override public boolean onCreate(){return true;}
    private String filename(Uri uri) {
        if(!AUTHORITY.equals(uri.getAuthority()) || uri.getPathSegments().size()!=1)return null;
        String n=uri.getLastPathSegment();
        if(n==null||!Catalog.FILE.matcher(n).matches()||!("/"+n).equals(uri.getEncodedPath()))return null;
        return n;
    }
    private File available(Uri uri) {
        String n=filename(uri);
        if(n==null)return null;
        Box box=(Box)getContext().getApplicationContext();
        Item row=box.db.find(n.substring(0,64));
        if(row==null||row.trashed()||!n.equals(row.filename()))return null;
        File f=box.db.file(row);
        return f.isFile()?f:null;
    }
    @Override public String getType(Uri uri){
        String n=filename(uri);
        return n==null?null:Item.mime(n.substring(65));
    }
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!"r".equals(mode))throw new FileNotFoundException("read only");
        File f=available(uri);
        if(f==null)throw new FileNotFoundException("unavailable");
        return ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] args,String order){
        if(projection==null)projection=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        MatrixCursor result=new MatrixCursor(projection,1);
        File f=available(uri);
        if(f!=null){
            Object[] fields=new Object[projection.length];
            for(int k=0;k<projection.length;k++){
                String name=projection[k];
                if(OpenableColumns.DISPLAY_NAME.equals(name))fields[k]="表情匣-"+f.getName().substring(0,12)+f.getName().substring(64);
                else if(OpenableColumns.SIZE.equals(name))fields[k]=f.length();
                else if("mime_type".equals(name))fields[k]=getType(uri);
            }
            result.addRow(fields);
        }
        return result;
    }
    @Override public Uri insert(Uri uri,ContentValues v){throw new UnsupportedOperationException();}
    @Override public int delete(Uri uri,String s,String[] a){throw new UnsupportedOperationException();}
    @Override public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
