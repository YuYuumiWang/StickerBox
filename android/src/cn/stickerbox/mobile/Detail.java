package cn.stickerbox.mobile;

import android.app.AlertDialog;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.os.SystemClock;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.util.*;
import static android.view.ViewGroup.LayoutParams.*;

final class Detail {
    final MainActivity a;final Ui u;final FrameLayout view;
    final LinearLayout base,actions,meta,tools,page,split,preview,side;
    final FrameLayout stage;
    final ArrayList<String> ids;
    final ImageView picture,fav,prev,next;
    final TextView count,dimensions,note,tags,caption,warning;
    final ScrollView scroll;
    TextView delete;
    Item current;
    int pos;
    long armed;
    boolean zoom;
    final Runnable unarm=()->disarm();
    FrameLayout lightbox;
    ImageView fullImage;

    Detail(MainActivity a,Item start,ArrayList<String> ids){
        this.a=a;u=a.u;this.ids=ids;current=start;pos=ids.indexOf(start.hash);
        view=new FrameLayout(a);view.setBackgroundColor(u.bg);view.setClickable(true);
        base=u.column();view.addView(base,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        LinearLayout header=u.line();u.pad(header,10,6,10,6);
        header.addView(u.iconBtn("back",a.picks==null?"返回图库":"返回随机推荐",u.ink,Color.TRANSPARENT,23,v->a.closeDetail()),u.lp(u.d(46),u.d(46)));
        count=u.single("",14,u.muted,false);count.setGravity(Gravity.CENTER);
        header.addView(count,u.weight(0,WRAP_CONTENT));
        fav=u.iconBtn("star","星标",u.ink,u.card,22,v->a.favorite(current));
        header.addView(fav,u.lp(u.d(44),u.d(44)));
        base.addView(header,u.lp(MATCH_PARENT,WRAP_CONTENT));
        split=u.line();base.addView(split,u.weight(MATCH_PARENT,0));
        side=u.column();split.addView(side,new LinearLayout.LayoutParams(0,MATCH_PARENT,1.35f));
        scroll=new ScrollView(a);scroll.setVerticalScrollBarEnabled(false);
        page=u.column();u.pad(page,16,0,16,12);
        scroll.addView(page);side.addView(scroll,u.weight(MATCH_PARENT,0));
        preview=u.column();page.addView(preview,u.lp(MATCH_PARENT,WRAP_CONTENT));
        stage=new FrameLayout(a);
        stage.setBackground(u.shape(u.card,25));stage.setClipToOutline(true);
        picture=new ImageView(a);picture.setScaleType(ImageView.ScaleType.FIT_CENTER);u.pad(picture,14,16);
        stage.addView(picture,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        preview.addView(stage,u.lp(MATCH_PARENT,stageHeight()));
        u.click(picture,"查看大图",v->expand());
        picture.setOnTouchListener(new View.OnTouchListener(){
            float x,y;
            @Override public boolean onTouch(View v,MotionEvent e){
                switch(e.getActionMasked()){
                    case MotionEvent.ACTION_DOWN:x=e.getX();y=e.getY();break;
                    case MotionEvent.ACTION_MOVE:
                        if(Math.abs(e.getX()-x)>u.d(13)&&Math.abs(e.getX()-x)>Math.abs(e.getY()-y)*1.4f)
                            v.getParent().requestDisallowInterceptTouchEvent(true);
                        break;
                    case MotionEvent.ACTION_UP:
                        float dx=e.getX()-x,dy=e.getY()-y;
                        if(Math.abs(dx)>u.d(42)&&Math.abs(dx)>Math.abs(dy)*1.4f)move(dx<0?1:-1);
                        else if(Math.abs(dx)+Math.abs(dy)<u.d(14))v.performClick();
                        break;
                }
                return true;
            }
        });
        LinearLayout strip=u.line();
        prev=u.iconBtn("left","上一张",u.muted,Color.TRANSPARENT,18,v->move(-1));
        next=u.iconBtn("right","下一张",u.muted,Color.TRANSPARENT,18,v->move(1));
        dimensions=u.single("",12,u.muted,false);dimensions.setGravity(Gravity.CENTER);
        dimensions.setAutoSizeTextTypeUniformWithConfiguration(9,12,1,android.util.TypedValue.COMPLEX_UNIT_SP);
        strip.addView(prev,u.lp(u.d(44),u.d(44)));strip.addView(dimensions,u.weight(0,WRAP_CONTENT));strip.addView(next,u.lp(u.d(44),u.d(44)));
        preview.addView(strip,u.lp(MATCH_PARENT,WRAP_CONTENT));
        tools=u.line();tools.setGravity(Gravity.CENTER);
        if(!start.trashed()){page.addView(tools,u.lp(MATCH_PARENT,WRAP_CONTENT));u.gap(page,11);}
        meta=u.column();u.pad(meta,16,13);
        LinearLayout section=u.line();section.addView(u.text("备注",13,u.muted,false),u.weight(0,WRAP_CONTENT));
        if(!start.trashed()){
            TextView edit=u.single("编辑",13,u.purple,true);u.pad(edit,8,6);edit.setCompoundDrawablePadding(u.d(4));
            edit.setCompoundDrawablesWithIntrinsicBounds(new Ui.Mark("edit",u.purple,u.d(14)),null,null,null);
            section.addView(edit);
        }
        meta.addView(section,u.lp(MATCH_PARENT,WRAP_CONTENT));u.gap(meta,4);
        note=u.text("",16,u.ink,true);note.setLineSpacing(u.d(4),1);
        meta.addView(note,u.lp(MATCH_PARENT,WRAP_CONTENT));
        tags=u.text("",13,u.purple,false);u.pad(tags,0,9,0,0);
        meta.addView(tags,u.lp(MATCH_PARENT,WRAP_CONTENT));
        caption=u.body("");u.pad(caption,0,11,0,1);
        meta.addView(caption,u.lp(MATCH_PARENT,WRAP_CONTENT));
        meta.setBackground(start.trashed()?u.shape(u.card,19):u.tap(u.card,19));
        if(!start.trashed())u.click(meta,"编辑备注和标签",v->edit());
        page.addView(meta,u.lp(MATCH_PARENT,WRAP_CONTENT));
        u.gap(page,10);
        warning=u.body("");warning.setGravity(Gravity.CENTER);warning.setTextSize(12);u.pad(warning,3,7);
        page.addView(warning,u.lp(MATCH_PARENT,WRAP_CONTENT));
        actions=u.line();u.pad(actions,16,12);actions.setBackgroundColor(u.card);
        side.addView(actions,u.lp(MATCH_PARENT,WRAP_CONTENT));
        resize();
        show();
    }
    int stageHeight(){
        int w=a.getResources().getDisplayMetrics().widthPixels,h=a.getResources().getDisplayMetrics().heightPixels;
        return Math.max(u.d(193),Math.min(Math.min(w-u.d(34),u.d(486)),Math.round(h*.354f)));
    }
    void resize(){
        boolean wide=a.landscape();
        if(wide&&preview.getParent()==page){
            page.removeView(preview);
            split.addView(preview,0,u.weight(0,MATCH_PARENT));
            u.pad(preview,14,0,0,2);
            scroll.scrollTo(0,0);
        }else if(!wide&&preview.getParent()==split){
            split.removeView(preview);
            page.addView(preview,0,u.lp(MATCH_PARENT,WRAP_CONTENT));
            u.pad(preview,0,0);
            scroll.scrollTo(0,0);
        }
        stage.setLayoutParams(wide?u.weight(MATCH_PARENT,0):u.lp(MATCH_PARENT,stageHeight()));
    }
    void show(){
        ImageView old=picture;Media.clear(old);disarm();scroll.scrollTo(0,0);
        int color=current.trashed()?u.red:u.muted;
        String where=current.trashed()?Gallery.left(current):current.mine?(current.pc>0?"手机与电脑都有副本":"手机添加 · 仅保存在本机"):"来自电脑图库";
        warning.setText(where);warning.setTextColor(color);
        count.setText((pos+1)+" / "+ids.size());
        prev.setEnabled(pos>0);prev.setAlpha(pos>0?1f:.27f);
        next.setEnabled(pos<ids.size()-1);next.setAlpha(pos<ids.size()-1?1f:.27f);
        dimensions.setText(current.ext.toUpperCase(Locale.ROOT)+" · "+current.width+" × "+current.height+" · "+Item.size(current.bytes)+(current.preview?" · 预览":""));
        updated(current);
        Media.detail(a.box,current,picture,()->a.say("原图暂时无法显示，请检查文件格式。"));
        actions.removeAllViews();tools.removeAllViews();delete=null;
        if(current.trashed()){
            fav.setVisibility(View.INVISIBLE);
            if(current.remoteUntil>0) {
                TextView explain=u.body("电脑已移入回收站，请在电脑上恢复后重新同步。");
                explain.setGravity(Gravity.CENTER);u.pad(explain,4,7);actions.addView(explain,u.weight(0,WRAP_CONTENT));
            }else{
                actions.addView(u.button("恢复到图库","sync",true,v->a.trash(current,false)),u.weight(0,u.d(52)));
            }
        }else{
            fav.setVisibility(View.VISIBLE);
            TextView copy=u.button("复制","copy",u.card,u.muted,v->a.copy(current));
            tools.addView(copy,u.weight(0,u.d(46)));u.gap(tools,7);
            TextView save=u.button("保存","download",u.card,u.muted,v->a.save(current));
            tools.addView(save,u.weight(0,u.d(46)));u.gap(tools,7);
            delete=u.button("移除","trash",u.card,u.red,v->remove());
            for(TextView button:new TextView[]{copy,save,delete}){button.setTextSize(13);u.pad(button,9,5);}
            tools.addView(delete,u.weight(0,u.d(46)));
            TextView system=u.button("分享","share",false,v->a.share(current,false));
            actions.addView(system,u.lp(u.d(112),u.d(52)));u.gap(actions,10);
            actions.addView(u.button("发给 QQ","send",true,v->a.share(current,true)),u.weight(0,u.d(52)));
        }
    }
    void move(int dx){
        int p=pos+dx;
        while(p>=0&&p<ids.size()){
            Item it=a.index.get(ids.get(p));
            if(it!=null&&!it.expired()&&(it.trashed()==current.trashed())){pos=p;current=it;show();return;}
            p+=dx;
        }
    }
    void updated(Item it){
        current=it;
        fav.setImageDrawable(new Ui.Mark(it.favorite()?"starOn":"star",it.favorite()?0xffffad23:u.ink,u.d(22)));
        fav.setContentDescription(it.favorite()?"取消星标":"加入星标");
        note.setText(it.title().isEmpty()?it.trashed()?"暂无备注":"点这里写备注":it.title());
        note.setTextColor(it.title().isEmpty()?u.muted:u.ink);
        tags.setText(it.labels().trim().isEmpty()?"":"#"+it.labels().trim().replaceAll("[,，\\s]+","   #"));
        tags.setVisibility(tags.length()==0?View.GONE:View.VISIBLE);
        caption.setVisibility(it.text.trim().isEmpty()?View.GONE:View.VISIBLE);
        caption.setText("图中文字   "+it.text);
    }
    void edit(){
        disarm();Item item=current;
        LinearLayout group=u.column();u.pad(group,23,9,23,0);
        EditText name=u.input("写下表情的意思",3);name.setText(item.title());name.setSelection(name.length());
        EditText labels=u.input("例如  猫猫  搞笑  开心",1);labels.setText(item.labels());
        group.addView(name,u.lp(MATCH_PARENT,WRAP_CONTENT));u.gap(group,13);
        group.addView(u.text("标签 · 用空格或逗号分隔",13,u.muted,false));u.gap(group,7);
        group.addView(labels,u.lp(MATCH_PARENT,WRAP_CONTENT));
        u.gap(group,10);group.addView(u.body(item.pc>0?"修改保存在手机上，下次同步会保留。":"保存后可以通过这些文字搜索表情。"));
        ScrollView container=new ScrollView(a);container.addView(group);
        AlertDialog dialog=new AlertDialog.Builder(a).setTitle("编辑备注和标签").setView(container)
                .setPositiveButton("保存",null).setNegativeButton("取消",null)
                .setNeutralButton(item.pc>0&&(item.ownNote!=null||item.ownTags!=null)?"用电脑备注":null,
                       (d,w)->a.write(()->a.box.db.edit(item,item.note,item.tags))).create();
        dialog.show();
        dialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener(v->{
            String n=name.getText().toString().trim(),t=labels.getText().toString().trim().replaceAll("[,，\\s]+"," ");
            if(n.length()>32768||t.length()>8192){name.setError("文字过长，请缩短后重试。");return;}
            a.write(()->a.box.db.edit(item,n,t));dialog.dismiss();
        });
    }
    void remove(){
        long now=SystemClock.elapsedRealtime();
        if(armed>now){disarm();a.trash(current,true);return;}
        armed=now+5000;
        warning.setText("仅移除手机副本 · 1 小时内可恢复");warning.setTextColor(u.red);
        delete.setText("确认移除");delete.setContentDescription("确认移除");
        delete.setCompoundDrawables(null,null,null,null);delete.setBackground(u.tap(0xffbf3951,15));delete.setTextColor(Color.WHITE);
        delete.postDelayed(unarm,5000);
    }
    void disarm(){
        if(delete==null||armed==0)return;
        delete.removeCallbacks(unarm);armed=0;
        delete.setText("移除");delete.setContentDescription("移除");delete.setTextColor(u.red);delete.setBackground(u.tap(u.card,16));
        u.marked(delete,"移除","trash",u.red,18);
        warning.setText(current.mine?(current.pc>0?"手机与电脑都有副本":"手机添加 · 仅保存在本机"):"来自电脑图库");
        warning.setTextColor(u.muted);
    }
    void tick(){
        if(current.trashed())warning.setText(Gallery.left(current));
        if(armed>0&&armed<=SystemClock.elapsedRealtime())disarm();
    }
    void pause(){disarm();animate(false);}
    void resume(){animate(true);}
    void animate(boolean on){
        ImageView v=zoom?fullImage:picture;
        if(v!=null&&v.getDrawable() instanceof Animatable){
            Animatable image=(Animatable)v.getDrawable();
            if(on)image.start();else image.stop();
        }
    }
    void expand(){
        if(zoom)return;
        disarm();zoom=true;
        lightbox=new FrameLayout(a);lightbox.setBackgroundColor(0xff101117);lightbox.setClickable(true);
        fullImage=new ImageView(a);fullImage.setScaleType(ImageView.ScaleType.FIT_CENTER);
        Media.layer(fullImage,current);
        lightbox.addView(fullImage,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        Drawable drawable=Media.takeOriginal(picture);
        if(drawable!=null){
            fullImage.setImageDrawable(drawable);animate(true);
        }else Media.detail(a.box,current,fullImage,()->a.say("原图无法显示"));
        ImageView close=u.iconBtn("close","关闭大图",Color.WHITE,0xb53b3b45,22,v->collapse());
        FrameLayout.LayoutParams lp=new FrameLayout.LayoutParams(u.d(44),u.d(44),Gravity.TOP|Gravity.END);
        lp.setMargins(0,u.d(14),u.d(14),0);lightbox.addView(close,lp);
        base.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        fullImage.setContentDescription(current.label());
        view.addView(lightbox,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        fullImage.setOnTouchListener(new Zoom());
    }
    class Zoom implements View.OnTouchListener{
        float px,py,startX,startY,scale=1f;
        final ScaleGestureDetector scaler=new ScaleGestureDetector(a,new ScaleGestureDetector.SimpleOnScaleGestureListener(){
            @Override public boolean onScale(ScaleGestureDetector d){change(scale*d.getScaleFactor());return true;}
        });
        final GestureDetector taps=new GestureDetector(a,new GestureDetector.SimpleOnGestureListener(){
            @Override public boolean onDown(MotionEvent e){return true;}
            @Override public boolean onSingleTapConfirmed(MotionEvent e){if(zoom)collapse();return true;}
            @Override public boolean onDoubleTap(MotionEvent e){if(zoom)change(scale>1.05f?1f:2.25f);return true;}
        });
        void change(float value){
            scale=Math.min(4f,Math.max(1,value));fullImage.setScaleX(scale);fullImage.setScaleY(scale);
            pan(fullImage.getTranslationX(),fullImage.getTranslationY());
        }
        void pan(float x,float y){
            float mx=fullImage.getWidth()*(scale-1)/2,my=fullImage.getHeight()*(scale-1)/2;
            fullImage.setTranslationX(Math.min(mx,Math.max(-mx,x)));fullImage.setTranslationY(Math.min(my,Math.max(-my,y)));
        }
        @Override public boolean onTouch(View v,MotionEvent e){
            scaler.onTouchEvent(e);taps.onTouchEvent(e);
            if(e.getActionMasked()==MotionEvent.ACTION_DOWN){px=e.getRawX();py=e.getRawY();startX=v.getTranslationX();startY=v.getTranslationY();}
            if(e.getActionMasked()==MotionEvent.ACTION_MOVE&&e.getPointerCount()==1&&scale>1)
                pan(startX+e.getRawX()-px,startY+e.getRawY()-py);
            return true;
        }
    }
    void collapse(){
        if(!zoom)return;
        Drawable d=Media.takeOriginal(fullImage);
        view.removeView(lightbox);zoom=false;
        base.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        if(d!=null){picture.setImageDrawable(d);animate(true);}
        else Media.detail(a.box,current,picture,()->a.say("原图无法显示"));
        lightbox=null;fullImage=null;
    }
    void close(){disarm();if(fullImage!=null)Media.clear(fullImage);Media.clear(picture);}
}
