package cn.stickerbox.mobile;

import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.text.*;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static android.view.ViewGroup.LayoutParams.*;

public class MainActivity extends Activity {
    static final int PACK=21, IMAGES=22, SAVE=23, TREE=24, CARRY=25;
    static final int HOME=0, STARS=1, RECENT=2, SYNC=3, TRASH=4;
    static final String[] NAMES={"表情匣","星标收藏","最近使用","同步与管理","回收站"};
    final String[] navNames={"图库","收藏","最近","同步"};
    Box box; Ui u;
    FrameLayout root,content;
    LinearLayout main,bottom;
    View busyView,banner;
    TextView busyCaption;
    ProgressBar busyProgress;
    final AtomicBoolean cancelled=new AtomicBoolean();
    ArrayList<Item> items=new ArrayList<>();
    final Map<String,Item> index=new HashMap<>();
    Gallery gallery; Detail detail; Picks picks; Sync sync;
    int page=HOME;
    boolean ready,active,loading,again,started;
    String saveHash;
    long nearest,pausedAt;
    final Runnable tick=new Runnable(){
        @Override public void run(){
            if(!active)return;
            long now=System.currentTimeMillis();
            if(nearest>0&&nearest<=now&&!loading&&busyView==null){nearest=0;refresh();}
            if(gallery!=null&&page==TRASH)gallery.tick();
            if(detail!=null)detail.tick();
            box.main.postDelayed(this,1000);
        }
    };

    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        box=(Box)getApplication();
        u=new Ui(this);
        if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);
        else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|
                (u.dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR));
        if(Build.VERSION.SDK_INT>=29)getWindow().setNavigationBarContrastEnforced(false);
        if(Build.VERSION.SDK_INT>=33)getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0,this::goBack);
        root=new FrameLayout(this);root.setBackgroundColor(u.bg);
        root.setOnApplyWindowInsetsListener((v,in)->{
            int l,r,t,b;
            if(Build.VERSION.SDK_INT>=30){
                Insets i=in.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()|WindowInsets.Type.displayCutout());
                l=i.left;r=i.right;t=i.top;b=i.bottom;
            }else{
                l=in.getSystemWindowInsetLeft();r=in.getSystemWindowInsetRight();t=in.getSystemWindowInsetTop();b=0;
            }
            if(v.getPaddingTop()!=t||v.getPaddingBottom()!=b||v.getPaddingLeft()!=l||v.getPaddingRight()!=r)v.setPadding(l,t,r,b);
            if(bottom!=null){
                boolean keyboard=Build.VERSION.SDK_INT>=30&&in.isVisible(WindowInsets.Type.ime());
                bottom.setVisibility(keyboard?View.GONE:View.VISIBLE);
            }
            return in;
        });
        main=u.column();root.addView(main,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        content=new FrameLayout(this);main.addView(content,u.weight(MATCH_PARENT,0));
        bottom=u.line();bottom.setBackgroundColor(u.card);main.addView(bottom,u.lp(MATCH_PARENT,u.d(69)));
        setContentView(root);
        sync=new Sync(this);
        if(state!=null){page=state.getInt("page",HOME);saveHash=state.getString("save");}
        ProgressBar progress=new ProgressBar(this);
        content.addView(progress,new FrameLayout.LayoutParams(u.d(36),u.d(36),Gravity.CENTER));
        nav();
    }
    @Override protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putInt("page",page);b.putString("save",saveHash);}
    @Override protected void onResume(){
        super.onResume();active=true;box.main.removeCallbacks(tick);box.main.post(tick);
        if(pausedAt>0&&SystemClock.elapsedRealtime()-pausedAt>=60000L&&detail==null&&busyView==null)started=false;
        if(busyView==null)refresh();
        if(detail!=null)detail.resume();
    }
    @Override protected void onPause(){
        super.onPause();active=false;pausedAt=SystemClock.elapsedRealtime();box.main.removeCallbacks(tick);
        if(detail!=null)detail.pause();
    }
    @Override protected void onDestroy(){
        box.main.removeCallbacks(tick);
        if(gallery!=null)gallery.dispose();
        if(detail!=null)detail.close();
        super.onDestroy();
    }
    @Override public void onConfigurationChanged(Configuration config){
        super.onConfigurationChanged(config);
        nav();
        if(gallery!=null)gallery.resize();
        if(detail!=null)detail.resize();
    }
    boolean landscape(){
        Configuration config=getResources().getConfiguration();
        return config.screenWidthDp>config.screenHeightDp&&config.screenWidthDp>=470;
    }
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);
        if(busyView!=null){say("正在处理上一批文件，请稍后重试。");return;}
        setIntent(intent);
        if(ready)incoming();
    }
    @Override public void onBackPressed(){goBack();}
    void goBack(){
        if(busyView!=null){say("请等待当前操作完成，或点取消。");return;}
        if(detail!=null){if(detail.zoom)detail.collapse();else closeDetail();return;}
        if(picks!=null){closePicks();return;}
        if(gallery!=null&&gallery.clearSearch())return;
        if(page!=HOME){navigate(page==TRASH?SYNC:HOME);return;}
        finish();
    }
    void hideKeyboard(){
        View v=getCurrentFocus();
        if(v!=null){getSystemService(InputMethodManager.class).hideSoftInputFromWindow(v.getWindowToken(),0);v.clearFocus();}
    }
    void nav(){
        boolean rail=landscape();
        int direction=rail?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL;
        if(main.getOrientation()!=direction){
            main.setOrientation(direction);
            content.setLayoutParams(rail?u.weight(0,MATCH_PARENT):u.weight(MATCH_PARENT,0));
            bottom.setOrientation(rail?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL);
            main.removeView(bottom);
            main.addView(bottom,rail?0:1,rail?u.lp(u.d(66),MATCH_PARENT):u.lp(MATCH_PARENT,u.d(69)));
        }
        bottom.removeAllViews();
        String[] icons={"grid","star","time","sync"};
        for(int j=0;j<4;j++){
            int tab=j;boolean selected=(page==TRASH?SYNC:page)==j;
            int color=selected?u.purple:u.muted;
            LinearLayout btn=u.column();btn.setGravity(Gravity.CENTER);
            btn.setBackground(u.tap(Color.TRANSPARENT,18));btn.setSelected(selected);
            ImageView mark=u.icon(icons[j],color,22);
            if(selected)mark.setBackground(u.shape(u.soft,18));
            btn.addView(mark,u.lp(u.d(54),u.d(32)));u.gap(btn,3);
            btn.addView(u.center(u.text(navNames[j],11.5f,color,selected)));
            u.click(btn,navNames[j],v->navigate(tab));bottom.addView(btn,rail?u.weight(MATCH_PARENT,0):u.weight(0,MATCH_PARENT));
        }
    }
    void navigate(int tab){
        if(busyView!=null)return;
        hideKeyboard();closeDetail();
        if(tab==page&&gallery!=null){gallery.top();return;}
        page=tab;nav();showPage();
    }
    void showPage(){
        if(!ready)return;
        closePicks();
        if(gallery!=null)gallery.dispose();
        content.removeAllViews();gallery=null;
        if(page==SYNC)content.addView(sync.page());
        else {
            gallery=new Gallery(this,page);
            content.addView(gallery.panel);
            gallery.update(false);
        }
    }
    void refresh(){
        if(loading){again=true;return;}
        loading=true;
        box.io.execute(()->{
            try{
                box.db.purge();
                ArrayList<Item> data=box.db.list();
                Sync.Status status=Sync.Status.read(box.db);
                box.main.post(()->{
                    if(isFinishing()||isDestroyed())return;
                    loading=false;
                    items=data;index.clear();nearest=0;sync.status=status;
                    for(Item i:data){
                        index.put(i.hash,i);
                        if(i.trashed()&&(nearest==0||nearest>i.until()))nearest=i.until();
                    }
                    if(!ready){
                        ready=true;showPage();
                    }else if(gallery!=null)gallery.update(true);
                    else if(page==SYNC&&busyView==null)sync.refreshPage();
                    if(picks!=null)picks.refresh();
                    if(detail!=null){
                        Item latest=index.get(detail.current.hash);
                        if(latest==null || latest.trashed()!=detail.current.trashed()||latest.expired())closeDetail();
                        else detail.updated(latest);
                    }
                    if(again){again=false;refresh();return;}
                    if(active&&!started){
                        started=true;
                        if(!incoming()&&detail==null&&picks==null&&busyView==null)sync.auto();
                    }
                });
            }catch(Exception e){box.main.post(()->{
                loading=false;
                if(!isFinishing()&&!isDestroyed())warn("暂时无法打开图库","请检查手机剩余空间后重新打开。");
            });}
        });
    }
    void write(Runnable block){
        box.io.execute(()->{
            try{block.run();box.main.post(this::refresh);}
            catch(Exception e){box.main.post(()->say("保存失败，请检查可用空间后重试。"));}
        });
    }
    void openPicks(){
        if(picks!=null||gallery==null||page==TRASH||detail!=null||busyView!=null)return;
        hideKeyboard();
        main.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        picks=new Picks(gallery);
        root.addView(picks.view,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
    }
    void closePicks(){
        if(picks==null)return;
        root.removeView(picks.view);picks=null;
        if(busyView==null&&detail==null)main.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
    }
    View underneathDetail(){return picks==null?main:picks.view;}
    void inspect(Item i){
        if(i.expired()){refresh();say("这张表情已到期。");return;}
        hideKeyboard();
        ArrayList<String> ids=new ArrayList<>();
        if(picks!=null)ids.addAll(picks.ids);
        else if(gallery!=null)for(Item row:gallery.visible)ids.add(row.hash);
        if(!ids.contains(i.hash))ids.add(i.hash);
        if(detail!=null)closeDetail();
        underneathDetail().setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        detail=new Detail(this,i,ids);root.addView(detail.view,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
    }
    void closeDetail(){
        if(detail==null)return;
        detail.close();root.removeView(detail.view);detail=null;
        if(busyView==null)underneathDetail().setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
    }
    void favorite(Item i){
        boolean value=!i.favorite();
        i.ownStar=value?1:0;
        if(detail!=null)detail.updated(i);
        write(()->box.db.star(i.hash,value));
        say(value?"已加入星标收藏":"已取消星标");
    }
    void record(Item i){write(()->box.db.used(i.hash));}
    void trash(Item i,boolean delete){
        String hash=i.hash;
        closeDetail();
        box.io.execute(()->{
            try{
                boolean ok=box.db.trash(hash,delete);
                box.main.post(()->{
                    refresh();
                    if(!ok){say("表情已变更或已过期");return;}
                    if(delete)say("已移入回收站，保留 1 小时","撤销",()->trash(i,false));
                    else say("已恢复到图库");
                });
            }catch(Exception err){box.main.post(()->say("操作未完成，请重试。"));}
        });
    }
    void share(Item i,boolean qq){
        if(i.trashed()||!box.db.file(i).isFile()){say("找不到原文件，请重新导入。");return;}
        Uri uri=OriginalProvider.uri(i);
        Intent intent=new Intent(Intent.ACTION_SEND).setType(i.mime()).putExtra(Intent.EXTRA_STREAM,uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        intent.setClipData(ClipData.newRawUri(i.displayName(),uri));
        if(qq) {
            try{
                Intent direct=new Intent(intent).setPackage("com.tencent.mobileqq");
                if(direct.resolveActivity(getPackageManager())!=null){startActivity(direct);record(i);return;}
            }catch(ActivityNotFoundException|SecurityException ignored){}
            say("未找到手机 QQ，已打开系统分享。");
        }
        try{
            Intent chooser=Intent.createChooser(intent,"分享原图");
            chooser.putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS,new ComponentName[]{getComponentName()});
            startActivity(chooser);
            record(i);
        }catch(ActivityNotFoundException|SecurityException err){say("没有可用的分享应用，可先保存原图。");}
    }
    void copy(Item i){
        if(i.trashed()||!box.db.file(i).isFile()){say("原图不可用。");return;}
        try{
            getSystemService(android.content.ClipboardManager.class).setPrimaryClip(ClipData.newUri(getContentResolver(),"表情图片",OriginalProvider.uri(i)));
            record(i);say("已复制图片。不支持粘贴时请用分享。");
        }catch(RuntimeException err){say("本机无法复制图片，请用分享。");}
    }
    void save(Item i){
        saveHash=i.hash;
        launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType(i.mime()).addCategory(Intent.CATEGORY_OPENABLE)
                .putExtra(Intent.EXTRA_TITLE,i.displayName()),SAVE);
    }
    void addMenu(){
        new AlertDialog.Builder(this).setTitle("添加到表情匣")
                .setItems(new String[]{"从手机选择图片","导入电脑同步包"},(d,n)->{if(n==0)chooseImages();else choosePack();})
                .setNegativeButton("取消",null).show();
    }
    void choosePack(){
        hideKeyboard();launch(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION),PACK);
    }
    void chooseImages(){
        hideKeyboard();launch(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION),IMAGES);
    }
    void launch(Intent request,int code){
        try{startActivityForResult(request,code);}
        catch(ActivityNotFoundException | SecurityException e){warn("无法选择文件","请启用安卓系统的“文件”应用后再试。");}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK||data==null)return;
        Uri u=data.getData();
        if(request==PACK&&u!=null)sync.inspect(u,null);
        if(request==TREE&&u!=null)sync.bind(u);
        if(request==CARRY&&u!=null)sync.writeReturn(u);
        if(request==IMAGES)addImages(readImages(data,false),false);
        if(request==SAVE&&u!=null&&saveHash!=null){
            String id=saveHash;saveHash=null;
            task("正在保存原图",false,p->{Item i=box.db.find(id);if(i==null)throw new java.io.IOException("原图已移除。");Media.save(box.db,i,u);return i;},
                 i->{say("已保存原文件");record(i);},null);
        }
    }
    boolean incoming(){
        Intent intent=getIntent();String action=intent.getAction();
        if(!Intent.ACTION_SEND.equals(action)&&!Intent.ACTION_SEND_MULTIPLE.equals(action))return false;
        setIntent(new Intent(Intent.ACTION_MAIN));
        try{addImages(readImages(intent,true),true);}
        catch(RuntimeException err){say("无法读取分享内容，请手动选择图片。");}
        return true;
    }
    ArrayList<Uri> readImages(Intent data,boolean share){
        LinkedHashSet<Uri> set=new LinkedHashSet<>();
        if(!share&&Media.allowed(data.getData()))set.add(data.getData());
        ClipData clip=data.getClipData();
        if(clip!=null)for(int j=0;j<Math.min(1000,clip.getItemCount());j++){
            Uri uri=clip.getItemAt(j).getUri();if(Media.allowed(uri))set.add(uri);
        }
        if(share&&set.isEmpty()&&data.getExtras()!=null){
            Object extra=data.getExtras().get(Intent.EXTRA_STREAM);
            if(extra instanceof Uri&&Media.allowed((Uri)extra))set.add((Uri)extra);
            else if(extra instanceof ArrayList)for(Object item:(ArrayList<?>)extra){
                if(set.size()>=1000)break;
                if(item instanceof Uri&&Media.allowed((Uri)item))set.add((Uri)item);
            }
        }
        return new ArrayList<>(set);
    }
    void addImages(List<Uri> data,boolean ask){
        if(data.isEmpty()){say("请选择可读取的图片文件。");return;}
        if(ask){
            new AlertDialog.Builder(this).setTitle("添加到手机图库？").setMessage("将 "+data.size()+" 张图片保存到表情匣，不会修改来源。")
                    .setPositiveButton("添加",(d,w)->addImages(data,false)).setNegativeButton("取消",null).show();return;
        }
        task("正在添加图片",true,p->Media.add(box.db,data,p),msg->{page=HOME;nav();showPage();refresh();say(msg);},null);
    }
    interface Work<T>{T run(Transfer.Progress progress)throws Exception;}
    interface Done<T>{void accept(T result);}
    <T> void task(String label,boolean cancel,Work<T> work,Done<T> success,Done<Exception> failure){
        if(!box.importing.compareAndSet(false,true)){say("正在处理上一批文件");return;}
        hideKeyboard();cancelled.set(false);busy(label,cancel);
        box.io.execute(()->{
            long[] last={0L};
            try{
                T result=work.run((pos,max)->{
                    if(cancelled.get())throw new java.io.IOException("已取消。");
                    long now=SystemClock.uptimeMillis();
                    if(now-last[0]<110&&pos!=max)return;
                    last[0]=now;
                    box.main.post(()->{
                        if(busyView==null)return;
                        busyCaption.setText(label+"   "+pos+" / "+max);
                        busyProgress.setIndeterminate(false);busyProgress.setMax(max);busyProgress.setProgress(pos);
                    });
                });
                box.main.post(()->{
                    idle();
                    if(isFinishing()||isDestroyed()){if(result instanceof Transfer.Plan)((Transfer.Plan)result).discard();return;}
                    success.accept(result);
                });
            }catch(Exception err){
                box.main.post(()->{
                    idle();
                    if(isFinishing()||isDestroyed())return;
                    refresh();
                    if(cancelled.get())say("已停止处理");
                    else if(failure!=null)failure.accept(err);
                    else warn("没有完成",Transfer.message(err));
                });
            }
        });
    }
    void busy(String label,boolean cancellable){
        FrameLayout fog=new FrameLayout(this);fog.setBackgroundColor(0x770e1021);fog.setClickable(true);fog.setFocusable(true);
        LinearLayout panel=u.column();panel.setGravity(Gravity.CENTER);u.pad(panel,22,24);panel.setBackground(u.shape(u.card,24));
        panel.addView(u.logo(42),u.lp(u.d(42),u.d(42)));u.gap(panel,16);
        busyCaption=u.center(u.text(label,15,u.ink,true));panel.addView(busyCaption);u.gap(panel,14);
        busyProgress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);busyProgress.setIndeterminate(true);
        panel.addView(busyProgress,u.lp(MATCH_PARENT,u.d(12)));
        if(cancellable){
            u.gap(panel,15);
            panel.addView(u.button("取消",null,false,v->{cancelled.set(true);v.setEnabled(false);}),u.lp(MATCH_PARENT,WRAP_CONTENT));
        }
        FrameLayout.LayoutParams lp=new FrameLayout.LayoutParams(Math.min(u.d(350),getResources().getDisplayMetrics().widthPixels-u.d(40)),WRAP_CONTENT,Gravity.CENTER);
        fog.setKeepScreenOn(true);
        underneathDetail().setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        if(detail!=null)detail.view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        fog.addView(panel,lp);busyView=fog;root.addView(fog,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
    }
    void idle(){
        if(busyView!=null)root.removeView(busyView);
        if(detail!=null)detail.view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        else underneathDetail().setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        busyView=null;box.importing.set(false);
    }
    void warn(String title,String msg){
        if(!isFinishing()&&!isDestroyed())new AlertDialog.Builder(this).setTitle(title).setMessage(msg).setPositiveButton("知道了",null).show();
    }
    void say(String msg){say(msg,null,null);}
    void say(String msg,String action,Runnable task){
        if(isFinishing()||isDestroyed())return;
        if(banner!=null)root.removeView(banner);
        LinearLayout row=u.line();banner=row;
        row.setBackground(u.shape(u.dark?0xffeceaf9:0xff292940,17));row.setElevation(u.d(5));
        int fg=u.dark?0xff242238:Color.WHITE;
        u.pad(row,16,action==null?13:4,12,action==null?13:4);
        TextView message=u.text(msg,14,fg,false);
        row.addView(message,u.weight(0,WRAP_CONTENT));
        if(action!=null){
            TextView link=u.button(action,null,Color.TRANSPARENT,u.dark?0xff5141cd:0xffc9c0ff,v->{root.removeView(row);task.run();});
            row.addView(link);
        }
        FrameLayout.LayoutParams lp=new FrameLayout.LayoutParams(Math.min(u.d(430),getResources().getDisplayMetrics().widthPixels-u.d(32)),WRAP_CONTENT,Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
        lp.bottomMargin=u.d(detail==null?85:88);
        root.addView(row,lp);row.setAlpha(0);row.setTranslationY(u.d(5));row.animate().alpha(1).translationY(0).setDuration(145).start();
        row.announceForAccessibility(msg);
        row.postDelayed(()->{if(banner==row){root.removeView(row);banner=null;}},action==null?2700:5000);
    }
}
