package cn.stickerbox.mobile;

import android.content.Context;
import android.net.Uri;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONException;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import javax.crypto.*;
import javax.crypto.spec.*;

/** Streaming reader for the desktop exporter. All file names are derived from authenticated fields. */
final class Transfer {
    static final int CHUNK=512*1024,MAX_INDEX=24*1024*1024,MAX_PREVIEW=4*1024*1024;
    static final String KEY_NAME="stickerbox.local-pairing.1";
    static final String BAD="同步包不完整或校验未通过。请重新传输 ZIP 文件，不要解压。";
    static final String NEED_FULL="需要电脑版的完整图库包。请先导入最新的“表情匣-完整图库.zip”。";
    static final String OLD="这个包比手机图库旧，已保留手机的最新版本。";

    static class CodeRequired extends IOException {
        CodeRequired(){super("需要电脑配对码");}
    }
    interface Progress {
        void tick(int index,int max)throws IOException;
    }
    static final class Plan {
        Uri source;
        String header;
        long rev,created,base,needed;
        boolean full,fromFolder;
        int added,removed,changed,hidden,send;
        byte[] key, fingerprint;
        final ArrayList<Item> rows=new ArrayList<>();
        final Map<Long,Long> dead=new HashMap<>();
        final Set<String> hashes=new HashSet<>();
        void discard(){if(key!=null)Arrays.fill(key,(byte)0);key=null;}
    }
    private static final class BundleInput implements Closeable{
        final ZipInputStream z;
        final DataInputStream in;
        BundleInput(Context context,Uri uri)throws IOException{
            if(!"content".equals(uri.getScheme())||OriginalProvider.AUTHORITY.equals(uri.getAuthority()))
                throw new IOException("请从系统文件选择器选择同步包。");
            InputStream stream=context.getContentResolver().openInputStream(uri);
            if(stream==null)throw new IOException("无法打开所选文件。");
            z=new ZipInputStream(new BufferedInputStream(stream,128*1024));
            in=new DataInputStream(z);
        }
        int entry(String name,int max)throws IOException{
            ZipEntry e=z.getNextEntry();
            if(e==null||!name.equals(e.getName())||e.getMethod()!=ZipEntry.STORED||
               e.getSize()<1||e.getSize()>max)throw new IOException(BAD);
            return (int)e.getSize();
        }
        byte[] read(String name,int max)throws IOException{
            byte[] bytes=new byte[entry(name,max)];
            in.readFully(bytes);
            end();
            return bytes;
        }
        void end()throws IOException{if(z.read()!=-1)throw new IOException(BAD);}
        byte[] block(SecretKey key,String aad,int plainSize)throws Exception{
            int length=in.readInt();
            if(length!=plainSize+28)throw new IOException(BAD);
            byte[] packed=new byte[length];in.readFully(packed);
            return decrypt(key,packed,aad);
        }
        @Override public void close()throws IOException{z.close();}
    }
    static String hex(byte[] b){
        char[] chars="0123456789abcdef".toCharArray(),dest=new char[b.length*2];
        for(int j=0;j<b.length;j++){dest[j*2]=chars[(b[j]>>>4)&15];dest[j*2+1]=chars[b[j]&15];}
        return new String(dest);
    }
    static byte[] raw(String hex){
        byte[] buf=new byte[hex.length()/2];
        for(int i=0;i<buf.length;i++)buf[i]=(byte)Integer.parseInt(hex.substring(i*2,i*2+2),16);
        return buf;
    }
    static byte[] ascii(String s){return s.getBytes(StandardCharsets.US_ASCII);}
    static byte[] hash(byte[] bytes)throws Exception{return MessageDigest.getInstance("SHA-256").digest(bytes);}
    private static SecretKey phoneKey(boolean create)throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if(ks.containsAlias(KEY_NAME))return (SecretKey)ks.getKey(KEY_NAME,null);
        if(!create)throw new CodeRequired();
        KeyGenerator gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(KEY_NAME,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).build());
        return gen.generateKey();
    }
    private static String wrap(Plan plan)throws Exception{
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,phoneKey(true));
        c.updateAAD(ascii(plan.header));
        byte[] iv=c.getIV(),encoded=c.doFinal(plan.key);
        if(iv.length!=12)throw new IOException("无法保存本机配对信息。");
        byte[] all=Arrays.copyOf(iv,iv.length+encoded.length);
        System.arraycopy(encoded,0,all,iv.length,encoded.length);
        return Base64.encodeToString(all,Base64.NO_WRAP);
    }
    private static byte[] decrypt(SecretKey key,byte[] packet,String aad)throws Exception{
        if(packet.length<28)throw new IOException(BAD);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key,new GCMParameterSpec(128,packet,0,12));
        c.updateAAD(ascii(aad));
        return c.doFinal(packet,12,packet.length-12);
    }
    static byte[] derive(Catalog db,String header,String code)throws Exception{
        if(code==null){
            String wrapped=db.get("wrapped","");
            if(wrapped.isEmpty())throw new CodeRequired();
            try{return decrypt(phoneKey(false),Base64.decode(wrapped,Base64.NO_WRAP),header);}
            catch(Exception e){throw new CodeRequired();}
        }
        String clean=code.replaceAll("[\\s-]","").toUpperCase(Locale.ROOT);
        if(!clean.matches("[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{12}"))
            throw new IOException("配对码应为 12 位字母或数字，请在电脑端查看。");
        PBEKeySpec spec=new PBEKeySpec(clean.toCharArray(),raw(header.substring(6)),240000,256);
        try{return SecretKeyFactory.getInstance("PBKDF2withHmacSHA256").generateSecret(spec).getEncoded();}
        finally{spec.clearPassword();}
    }
    static Plan inspect(Catalog db,Uri uri,String code)throws Exception{
        db.purge();
        Plan p=new Plan();p.source=uri;
        try(BundleInput input=new BundleInput(db.app,uri)){
            p.header=new String(input.read("box",64),StandardCharsets.US_ASCII);
            if(!p.header.matches("SBOX1/[0-9a-f]{32}"))throw new IOException(BAD);
            String linked=db.get("identity","");
            if(!linked.isEmpty()&&!linked.equals(p.header))
                throw new IOException("这份同步包来自其他图库，未覆盖已配对的电脑。");
            p.key=derive(db,p.header,code);
            byte[] manifest=input.read("catalog",MAX_INDEX+28);
            p.fingerprint=hash(manifest);
            byte[] plain;
            try{plain=decrypt(new SecretKeySpec(p.key,"AES"),manifest,p.header+"/catalog");}
            catch(BadPaddingException e){throw new IOException(code==null?BAD:"配对码不正确或文件损坏，请核对后重试。");}
            parse(db,p,new JSONObject(new String(plain,StandardCharsets.UTF_8)));
        }catch(Exception e){p.discard();throw e;}
        return p;
    }
    private static void parse(Catalog db,Plan p,JSONObject obj)throws Exception{
        if(obj.getInt("format")!=1)throw new IOException("请升级安卓表情匣后重试。");
        p.rev=obj.getLong("rev");p.base=obj.getLong("base");p.created=obj.getLong("created");p.full=obj.getBoolean("full");
        if(p.rev<=0||p.created<=0||p.base<=0||p.base>p.rev||p.full&&p.base!=p.rev)throw new IOException(BAD);
        if(p.rev<db.number("rev"))throw new IOException(OLD);
        if(!p.full&&p.base!=db.number("base"))throw new IOException(NEED_FULL);
        Set<Long> ids=new HashSet<>(),blocked=db.muted();
        Map<Long,Item> oldPC=new HashMap<>(); Map<String,Item> oldByDigest=new HashMap<>();
        for(Item old:db.list()){
            if(old.pc>0)oldPC.put(old.pc,old);
            oldByDigest.put(old.hash,old);
        }
        JSONArray items=obj.getJSONArray("items");
        if(items.length()>50000)throw new IOException(BAD);
        for(int j=0;j<items.length();j++){
            JSONObject r=items.getJSONObject(j);
            Item i=new Item();
            i.pc=r.getLong("id");i.hash=r.getString("hash");i.ext=r.getString("ext");
            i.width=r.getInt("w"); i.height=r.getInt("h");i.bytes=r.getLong("bytes");i.thumb=r.getInt("thumb");
            i.time=r.getLong("time");i.preview=r.getBoolean("preview");i.gif=r.getBoolean("gif");
            i.note=r.getString("note");i.tags=r.getString("tags");i.text=r.getString("text");
            i.star=r.getBoolean("star");i.send=r.getBoolean("send");
            if(i.pc<=0||!ids.add(i.pc)||!Catalog.HASH.matcher(i.hash).matches()||!p.hashes.add(i.hash)||
                !Catalog.EXT.matcher(i.ext).matches()||i.bytes<=0||i.bytes>100L*1024*1024||
                i.thumb<=0||i.thumb>MAX_PREVIEW||i.width<=0||i.height<=0||i.width*(long)i.height>40000000||
                p.full&&!i.send||i.note.length()>131072||i.tags.length()>131072||i.text.length()>131072)
                throw new IOException(BAD);
            p.rows.add(i);
            if(i.send)p.send++;
            if(blocked.contains(i.pc)){p.hidden++;continue;}
            if(!db.stored(i)){
                if(!i.send)throw new IOException(NEED_FULL);
                p.needed+=i.bytes+i.thumb;
            }
            Item prev=oldPC.get(i.pc);
            if(prev==null&&!oldByDigest.containsKey(i.hash))p.added++;
            else if(prev==null||prev.remoteUntil>0||!prev.hash.equals(i.hash)||!prev.note.equals(i.note)||
                    !prev.tags.equals(i.tags)||!prev.text.equals(i.text)||prev.star!=i.star||
                    prev.preview!=i.preview||prev.time!=i.time)p.changed++;
        }
        JSONArray trash=obj.getJSONArray("trash");
        for(int j=0;j<trash.length();j++){
            JSONArray row=trash.getJSONArray(j);
            long id=row.getLong(0),until=row.getLong(1);
            if(id<=0||ids.contains(id)||p.dead.containsKey(id)||until<1||until>p.created+Catalog.HOUR+60000)
                throw new IOException(BAD);
            p.dead.put(id,until);
        }
        for(Item old:oldPC.values())if(!old.mine&&!ids.contains(old.pc)&&!p.hashes.contains(old.hash))p.removed++;
    }
    static void install(Catalog db,Plan p,boolean reset,Progress progress)throws Exception{
        if(p.key==null)throw new IOException("请重新选择同步包。");
        final byte[] key=p.key;
        try{
            db.purge();
            String identity=db.get("identity","");
            if(!identity.isEmpty()&&!p.header.equals(identity))throw new IOException("配对设备已变化。");
            if(p.rev<db.number("rev"))throw new IOException(OLD);
            if(!p.full&&p.base!=db.number("base"))throw new IOException(NEED_FULL);
            Set<Long> skip=reset?Collections.emptySet():db.muted();
            long required=0;
            for(Item i:p.rows)if(!skip.contains(i.pc)&&!db.stored(i))required+=i.bytes+i.thumb;
            if(db.originals.getUsableSpace()<required+24L*1024*1024)throw new IOException("手机空间不足，至少需要 "+Item.size(required+24L*1024*1024)+" 可用空间。");
            String wrapped=wrap(p);
            SecretKeySpec aes=new SecretKeySpec(key,"AES");
            int done=0;
            try(BundleInput input=new BundleInput(db.app,p.source)){
                if(!Arrays.equals(ascii(p.header),input.read("box",64))||
                   !MessageDigest.isEqual(p.fingerprint,hash(input.read("catalog",MAX_INDEX+28))))throw new IOException(BAD);
                for(Item item:p.rows){
                    progress.tick(done,p.rows.size());
                    if(item.send){
                        int rawLen=(int)item.bytes;
                        int chunks=(rawLen+CHUNK-1)/CHUNK;
                        int size=rawLen+item.thumb+(chunks+1)*32;
                        if(input.entry("i/"+item.pc,size)!=size)throw new IOException(BAD);
                        readItem(db,input,item,aes,p,skip.contains(item.pc),progress,done);
                        input.end();
                    }else if(!skip.contains(item.pc)&&!db.stored(item))throw new IOException(NEED_FULL);
                    done++;
                }
                if(input.z.getNextEntry()!=null)throw new IOException(BAD);
                progress.tick(done,p.rows.size());
            }
            db.reconcile(p,reset,wrapped);
        }finally{
            p.discard();
            db.sweep();
        }
    }
    private static void readItem(Catalog db,BundleInput input,Item i,SecretKey key,Plan plan,boolean skip,Progress progress,int done)throws Exception{
        String aad=plan.header+"/"+plan.rev+"/"+i.pc+"/"+i.hash+"/";
        byte[] thumbnail=input.block(key,aad+"p",i.thumb);
        File temp=new File(db.staging,"image.part"),tmpThumb=new File(db.staging,"thumb.part");
        // A full reimport also repairs a local image with the right length but damaged bytes.
        boolean save=!skip&&(!db.stored(i)||plan.full&&!intact(db.file(i),i.hash));
        boolean savePreview=save||!skip&&plan.full&&!intact(db.thumb(i),hex(hash(thumbnail)));
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        int remaining=(int)i.bytes,block=0;
        try(OutputStream out=save?new BufferedOutputStream(new FileOutputStream(temp)):null){
            while(remaining>0){
                int length=Math.min(remaining,CHUNK);
                byte[] bytes=input.block(key,aad+block,length);
                if(bytes.length!=length)throw new IOException(BAD);
                if(out!=null)out.write(bytes);
                digest.update(bytes);remaining-=length;
                if(++block%4==0)progress.tick(done,plan.rows.size());
            }
        }
        if(!i.hash.equals(hex(digest.digest())))throw new IOException(BAD);
        if(savePreview){
            try(FileOutputStream out=new FileOutputStream(tmpThumb)){out.write(thumbnail);}
            if(save)Catalog.promote(temp,db.file(i));
            Catalog.promote(tmpThumb,db.thumb(i));
        }
    }
    private static boolean intact(File file,String expected)throws Exception{
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)){
            byte[] data=new byte[(int)Math.min(65536,Math.max(1,file.length()))];
            int n;
            while((n=in.read(data))!=-1)digest.update(data,0,n);
        }catch(IOException e){return false;}
        return expected.equals(hex(digest.digest()));
    }
    static String message(Throwable err){
        if(err instanceof SecurityException)return "无法读取所选文件，请重新授权系统文件选择器。";
        if(err instanceof FileNotFoundException)return "文件暂时不可用，请先下载到手机再选择。";
        if(err instanceof JSONException || err instanceof java.util.zip.ZipException ||
                err instanceof EOFException || err instanceof BadPaddingException || err instanceof IllegalArgumentException)return BAD;
        if(err instanceof android.database.sqlite.SQLiteFullException)return "手机空间不足，旧图库仍保留。";
        if(err instanceof IOException&&err.getMessage()!=null&&err.getMessage().matches("(?s).*[\\u4e00-\\u9fff].*"))return err.getMessage();
        return "处理失败，请确认文件完整、手机有足够空间，然后重试。";
    }
}
