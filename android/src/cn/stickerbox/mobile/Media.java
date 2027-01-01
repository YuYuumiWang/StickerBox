package cn.stickerbox.mobile;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.Build;
import android.widget.ImageView;

import java.io.*;
import java.lang.ref.WeakReference;
import java.security.MessageDigest;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

final class Media {
    static final int LIMIT=100*1024*1024;
    static boolean allowed(Uri uri){
        return uri!=null && "content".equals(uri.getScheme()) && uri.getAuthority()!=null &&
                !OriginalProvider.AUTHORITY.equals(uri.getAuthority());
    }
    static String extension(String mime){
        if(mime==null)return "";
        switch(mime){
            case "image/jpeg":return "jpg";
            case "image/png":return "png";
            case "image/gif":return "gif";
            case "image/webp":return "webp";
            case "image/bmp":case "image/x-ms-bmp":return "bmp";
            case "image/avif":return "avif";
            default:return "";
        }
    }
    static void target(ImageDecoder decoder,ImageDecoder.ImageInfo info,int side){
        int w=info.getSize().getWidth(),h=info.getSize().getHeight();
        if(w<1||h<1||w*(long)h>40000000L)throw new IllegalArgumentException("图片尺寸超出限制");
        if(Math.max(w,h)>side){
            float ratio=(float)side/Math.max(w,h);
            decoder.setTargetSize(Math.max(1,Math.round(w*ratio)),Math.max(1,Math.round(h*ratio)));
        }
    }
    static void transfer(InputStream in,OutputStream out,MessageDigest md)throws IOException{
        byte[] bytes=new byte[65536];int n;long total=0;
        while((n=in.read(bytes))!=-1){
            if(n==0)continue;
            total+=n;
            if(total>LIMIT)throw new IOException("请使用 100 MB 以内的图片。");
            if(md!=null)md.update(bytes,0,n);
            out.write(bytes,0,n);
        }
        if(total==0)throw new IOException("文件为空。");
    }
    static String add(Catalog db,List<Uri> selected,Transfer.Progress progress)throws Exception{
        int added=0,seen=0,failed=0,trash=0;
        File raw=new File(db.staging,"local.part"),prev=new File(db.staging,"local-preview.part");
        db.purge();
        try{
            for(int j=0;j<selected.size();j++){
                progress.tick(j,selected.size());
                Uri uri=selected.get(j);
                if(!allowed(uri)){failed++;continue;}
                try{
                    MessageDigest h=MessageDigest.getInstance("SHA-256");
                    try(InputStream stream=db.app.getContentResolver().openInputStream(uri);
                        OutputStream out=new BufferedOutputStream(new FileOutputStream(raw))){
                        if(stream==null)throw new IOException();
                        transfer(stream,out,h);
                    }
                    String hash=Transfer.hex(h.digest());
                    Item old=db.find(hash);
                    if(old!=null&&old.trashed()){trash++;continue;}
                    if(old!=null&&db.stored(old)){
                        if(!old.mine)db.putLocal(old);
                        seen++;continue;
                    }
                    Item i=new Item();
                    i.hash=hash;i.bytes=raw.length();i.mine=true;i.time=System.currentTimeMillis()/1000L;
                    Bitmap thumb=ImageDecoder.decodeBitmap(ImageDecoder.createSource(raw),(d,info,s)->{
                        target(d,info,420);d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                        i.ext=extension(info.getMimeType());i.gif=info.isAnimated();
                        i.width=info.getSize().getWidth();i.height=info.getSize().getHeight();
                    });
                    try(FileOutputStream out=new FileOutputStream(prev)){
                        if(!Catalog.EXT.matcher(i.ext).matches()||!thumb.compress(Bitmap.CompressFormat.WEBP,90,out))throw new IOException();
                    }finally{thumb.recycle();}
                    Catalog.promote(raw,db.file(i)); Catalog.promote(prev,db.thumb(i));
                    db.putLocal(i);added++;
                }catch(Exception e){failed++;}
            }
        }finally{raw.delete();prev.delete();}
        return "新增 "+added+" 张"+(seen==0?"":"，重复 "+seen+" 张")+(trash==0?"":"，回收站已有 "+trash+" 张")+
                (failed==0?"":"，未能读取 "+failed+" 张");
    }
    static void save(Catalog db,Item i,Uri uri)throws IOException{
        if(!allowed(uri)||db.find(i.hash)==null||i.trashed())throw new IOException("无法另存此图片。");
        try(InputStream in=new BufferedInputStream(new FileInputStream(db.file(i)));
            OutputStream stream=db.app.getContentResolver().openOutputStream(uri,"w")){
            if(stream==null)throw new IOException();
            transfer(in,stream,null);
        }
    }

    static final class Request {
        final AtomicBoolean cancelled=new AtomicBoolean(false);
        void stop(){cancelled.set(true);}
    }
    static void clear(ImageView icon){
        if(icon.getTag() instanceof Request)((Request)icon.getTag()).stop();
        icon.setTag(null);
        Drawable old=icon.getDrawable();
        if(old instanceof Animatable)((Animatable)old).stop();
        icon.setImageDrawable(null);
    }
    static void thumbnail(Box b,Item item,ImageView icon,int width){
        clear(icon);
        int bucket=width<=207?208:420;
        String key=item.hash+":"+bucket;
        Bitmap known=b.cache.get(key);
        if(known!=null){icon.setImageBitmap(known);return;}
        Request req=new Request();icon.setTag(req);
        WeakReference<ImageView> ref=new WeakReference<>(icon);
        b.art.execute(()->{
            if(req.cancelled.get())return;
            Bitmap result=b.cache.get(key);
            if(result==null){
                try{
                    BitmapFactory.Options params=new BitmapFactory.Options();
                    params.inSampleSize=bucket==208&&Math.max(item.width,item.height)>350?2:1;
                    result=BitmapFactory.decodeFile(b.db.thumb(item).getPath(),params);
                    if(result==null)result=ImageDecoder.decodeBitmap(ImageDecoder.createSource(b.db.file(item)),
                            (d,info,s)->{target(d,info,bucket);d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);});
                    if(result!=null)b.cache.put(key,result);
                }catch(Exception e){return;}
            }
            final Bitmap ready=result;
            b.main.post(()->{
                ImageView target=ref.get();
                if(target!=null&&!req.cancelled.get()&&target.getTag()==req)target.setImageBitmap(ready);
            });
        });
    }
    static void detail(Box b,Item i,ImageView image,Runnable fail){
        clear(image);
        layer(image,i);
        Bitmap known=b.cache.get(i.hash+":420");
        if(known==null)known=b.cache.get(i.hash+":208");
        if(known!=null)image.setImageBitmap(known);
        Request request=new Request();image.setTag(request);
        b.art.execute(()->{
            if(request.cancelled.get())return;
            try{
                Drawable result=ImageDecoder.decodeDrawable(ImageDecoder.createSource(b.db.file(i)),
                        (d,info,s)->{
                            target(d,info,info.isAnimated()?1080:1920);
                            if(Build.VERSION.SDK_INT==28&&info.isAnimated())d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                        });
                b.main.post(()->{
                    if(request.cancelled.get()||image.getTag()!=request)return;
                    image.setTag(null);
                    image.setImageDrawable(result);
                    if(result instanceof Animatable)((Animatable)result).start();
                });
            }catch(Exception e){
                b.main.post(()->{if(image.getTag()==request)fail.run();});
            }
        });
    }
    static void layer(ImageView image,Item item){
        // On API 28 a hardware-rendered AnimatedImageDrawable may draw no frames.
        if(Build.VERSION.SDK_INT==28)
            image.setLayerType(item.gif?ImageView.LAYER_TYPE_SOFTWARE:ImageView.LAYER_TYPE_NONE,null);
    }
    static Drawable takeOriginal(ImageView image){
        // Never promote a cached still to full view while the original is decoding.
        Drawable original=image.getTag() instanceof Request?null:image.getDrawable();
        clear(image);
        return original;
    }
}
