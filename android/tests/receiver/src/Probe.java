package cn.stickerbox.probe;
import android.app.Activity;
import android.os.Bundle;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import java.security.MessageDigest;
import java.io.InputStream;
import android.widget.TextView;

/** Test-only offline receiver. Accepts synthetic app content only. */
public final class Probe extends Activity {
    protected void onCreate(Bundle s) {
        super.onCreate(s);
        TextView label=new TextView(this);
        label.setGravity(17);
        setContentView(label);
        Intent request=getIntent();
        if("cn.stickerbox.probe.ADD".equals(request.getAction())) {
            Uri u=Uri.parse("content://cn.stickerbox.probe.sample/photo.png");
            Intent add=new Intent(Intent.ACTION_SEND).setClassName("cn.stickerbox.mobile","cn.stickerbox.mobile.MainActivity")
                .setType("image/png").putExtra(Intent.EXTRA_STREAM,u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            add.setClipData(ClipData.newRawUri("Sample",u));
            startActivity(add);finish();return;
        }
        String result;
        try{
            Uri uri=(Uri)request.getParcelableExtra(Intent.EXTRA_STREAM);
            if(!"cn.stickerbox.mobile.originals".equals(uri.getAuthority()))throw new Exception("Unexpected source");
            long bytes=0,reported=0;
            ContentResolver cr=getContentResolver();
            try(Cursor c=cr.query(uri,null,null,null,null)){
                if(!c.moveToFirst()||!c.getString(0).endsWith(uri.getLastPathSegment().substring(64)))throw new Exception("Name");
                reported=c.getLong(1);
            }
            MessageDigest sha=MessageDigest.getInstance("SHA-256");
            try(InputStream in=cr.openInputStream(uri)){
                byte[] data=new byte[65536];int n;
                while((n=in.read(data))>0){sha.update(data,0,n);bytes+=n;}
            }
            StringBuilder hex=new StringBuilder();
            for(byte b:sha.digest())hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
            if(!uri.getLastPathSegment().startsWith(hex.toString())||bytes!=reported||bytes==0||!request.getType().equals(cr.getType(uri)))
                throw new Exception("Bytes or MIME");
            result="PASS "+request.getType()+" "+bytes+" "+hex;
        }catch(Exception e){result="FAIL "+e.getClass().getName()+" "+e.getMessage();}
        label.setText(result);android.util.Log.i("BoxQA",result);
    }
}
