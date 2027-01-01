package cn.stickerbox.mobile;

import android.net.Uri;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;
import javax.crypto.*;
import javax.crypto.spec.SecretKeySpec;

/** Return only previously unlinked phone originals, using the key of the paired computer. */
final class Carry {
    static boolean wanted(Item i){return i.mine&&i.pc==0&&!i.trashed();}
    static int write(Catalog db,Uri destination,Transfer.Progress progress)throws Exception{
        if(!Media.allowed(destination))throw new IOException("请在手机上选择存放位置。");
        String identity=db.get("identity","");
        if(!identity.matches("SBOX1/[0-9a-f]{32}"))throw new IOException("请先导入电脑图库。");
        String header="SRET1/"+identity.substring(6);
        String id=UUID.randomUUID().toString();
        ArrayList<Item> rows=new ArrayList<>();
        JSONArray all=new JSONArray();
        for(Item i:db.list()){
            if(!wanted(i))continue;
            if(!db.file(i).isFile()||db.file(i).length()!=i.bytes)throw new IOException("手机中的一张图片已不可用，请检查后重试。");
            rows.add(i);
            all.put(new JSONObject().put("hash",i.hash).put("ext",i.ext).put("bytes",i.bytes)
                    .put("note",i.title()).put("tags",i.labels()).put("star",i.favorite()));
        }
        if(rows.isEmpty())throw new IOException("没有需要传回电脑的新图。");
        byte[] index=new JSONObject().put("format",1).put("batch",id).put("items",all).toString().getBytes("UTF-8");
        if(index.length>Transfer.MAX_INDEX||rows.size()>50000)throw new IOException("本次图片数量过多。");
        byte[] raw;
        try{raw=Transfer.derive(db,identity,null);}
        catch(Transfer.CodeRequired e){throw new IOException("请先重新导入电脑同步包，恢复配对。");}
        SecretKey key;
        try{key=new SecretKeySpec(raw,"AES");}finally{Arrays.fill(raw,(byte)0);}
        OutputStream output=db.app.getContentResolver().openOutputStream(destination,"w");
        if(output==null)throw new IOException("无法写入所选位置。");
        try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(output,128*1024))){
            zip.setLevel(Deflater.NO_COMPRESSION);
            entry(zip,"box",Transfer.ascii(header));
            entry(zip,"catalog",seal(key,index,index.length,header+"/catalog"));
            byte[] data=new byte[Transfer.CHUNK];
            for(int n=0;n<rows.size();n++){
                Item i=rows.get(n);
                progress.tick(n,rows.size());
                String prefix=header+"/"+id+"/"+n+"/"+i.hash+"/";
                zip.putNextEntry(new ZipEntry("i/"+n));
                MessageDigest sha=MessageDigest.getInstance("SHA-256");
                try(DataInputStream in=new DataInputStream(new FileInputStream(db.file(i)))){
                    int remaining=(int)i.bytes,block=0;
                    while(remaining>0){
                        progress.tick(n,rows.size());
                        int size=Math.min(remaining,data.length);
                        in.readFully(data,0,size);
                        sha.update(data,0,size);
                        byte[] encrypted=seal(key,data,size,prefix+block);
                        zip.write(encrypted);
                        remaining-=size;block++;
                    }
                    if(in.read()!=-1||!i.hash.equals(Transfer.hex(sha.digest())))
                        throw new IOException("原图校验失败，请重新添加该图片后再试。");
                }
                zip.closeEntry();
            }
            progress.tick(rows.size(),rows.size());
            // The desktop requires this final authenticated marker even when a provider
            // closes a cancelled stream as a syntactically valid ZIP.
            entry(zip,"done",seal(key,Transfer.ascii(id),id.length(),header+"/done"));
        }
        return rows.size();
    }
    private static void entry(ZipOutputStream zip,String name,byte[] content)throws IOException{
        zip.putNextEntry(new ZipEntry(name));
        zip.write(content);
        zip.closeEntry();
    }
    private static byte[] seal(SecretKey key,byte[] data,int size,String aad)throws Exception{
        Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE,key);
        cipher.updateAAD(Transfer.ascii(aad));
        byte[] nonce=cipher.getIV();
        if(nonce==null||nonce.length!=12)throw new IOException("当前系统无法加密文件。");
        byte[] packet=new byte[size+28];
        System.arraycopy(nonce,0,packet,0,nonce.length);
        if(cipher.doFinal(data,0,size,packet,12)!=size+16)throw new IOException("手机加密未完成。");
        return packet;
    }
}
