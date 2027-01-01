package cn.stickerbox.mobile;

import android.app.Application;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class Box extends Application {
    final ExecutorService io=Executors.newSingleThreadExecutor();
    final ThreadPoolExecutor art=new ThreadPoolExecutor(2,2,20,TimeUnit.SECONDS,
            new LinkedBlockingQueue<Runnable>(96),new ThreadPoolExecutor.DiscardOldestPolicy());
    final Handler main=new Handler(Looper.getMainLooper());
    final AtomicBoolean importing=new AtomicBoolean();
    LruCache<String,Bitmap> cache;
    Catalog db;
    @Override public void onCreate(){
        super.onCreate();
        db=new Catalog(this);
        int bytes=(int)Math.min(32L*1024*1024,Runtime.getRuntime().maxMemory()/7);
        cache=new LruCache<String,Bitmap>(bytes){
            @Override protected int sizeOf(String key,Bitmap b){return b.getAllocationByteCount();}
        };
        art.allowCoreThreadTimeOut(true);
        io.execute(()->{
            try {db.purge();db.sweep();db.schedule();}
            catch(RuntimeException e){android.util.Log.w("StickerBox","Startup cleanup deferred");}
        });
    }
    @Override public void onTrimMemory(int level){
        super.onTrimMemory(level);
        if(cache!=null && level>=TRIM_MEMORY_UI_HIDDEN)cache.evictAll();
    }
}
