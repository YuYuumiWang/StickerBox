package cn.stickerbox.mobile;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.database.Cursor;
import android.provider.DocumentsContract;
import static android.provider.DocumentsContract.Document.*;
import java.io.IOException;
import java.util.*;

/** User-selected transfer directory. Accept the filenames produced by the exporter and numbered copies. */
final class Folders {
    static final String FULL="表情匣-完整图库.zip",UPDATE="表情匣-增量更新.zip";
    static final long DAY=86400000L;
    static void remember(Context context,Uri uri)throws IOException{
        if(!Media.allowed(uri)||!DocumentsContract.isTreeUri(uri))throw new IOException("请选择存放同步包的文件夹。");
        context.getContentResolver().takePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);
    }
    static void forget(Context context,String location){
        if(location.isEmpty())return;
        try{context.getContentResolver().releasePersistableUriPermission(Uri.parse(location),Intent.FLAG_GRANT_READ_URI_PERMISSION);}
        catch(RuntimeException ignored){}
    }
    static Transfer.Plan newest(Catalog db,String location)throws Exception{
        if(location.isEmpty())throw new IOException("请先选择同步文件夹。");
        Uri tree=Uri.parse(location);
        Uri children=DocumentsContract.buildChildDocumentsUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
        List<Uri> found=new ArrayList<>();
        try(Cursor c=db.app.getContentResolver().query(children,new String[]{COLUMN_DOCUMENT_ID,COLUMN_DISPLAY_NAME},null,null,null)){
            if(c==null)throw new IOException("无法打开文件夹，请重新选择。");
            while(c.moveToNext()){
                String name=c.getString(1);
                if(name==null)continue;
                name=name.replaceFirst("\\s*[（(][0-9]{1,5}[）)](?=\\.zip$)","");
                if(!FULL.equals(name)&&!UPDATE.equals(name))continue;
                if(found.size()>=12)throw new IOException("同步包太多，请用“导入同步包”直接选择最新的 ZIP。");
                found.add(DocumentsContract.buildDocumentUriUsingTree(tree,c.getString(0)));
            }
        }
        if(found.isEmpty())throw new IOException("未找到同步包。请将电脑生成的 ZIP 原样放入所选文件夹。");
        Transfer.Plan latest=null;
        Exception error=null;
        long current=db.number("rev");
        for(Uri uri:found){
            try{
                Transfer.Plan p=Transfer.inspect(db,uri,null);
                if(p.rev<=current||latest!=null&&p.rev<=latest.rev)p.discard();
                else{
                    if(latest!=null)latest.discard();
                    latest=p;latest.fromFolder=true;
                }
            }catch(Exception e){if(!Transfer.OLD.equals(e.getMessage()))error=e;}
        }
        if(latest==null&&error!=null)throw error;
        return latest;
    }
}
