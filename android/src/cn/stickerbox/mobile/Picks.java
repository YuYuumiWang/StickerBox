package cn.stickerbox.mobile;

import android.graphics.Color;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.concurrent.ThreadLocalRandom;
import static android.view.ViewGroup.LayoutParams.*;

/** A separate selection, leaving the gallery and its filters mounted underneath. */
final class Picks {
    final Gallery gallery;
    final MainActivity a;
    final Ui u;
    final FrameLayout view;
    final ScrollView scroll;
    final LinearLayout rows;
    final TextView again;
    final ArrayList<String> ids=new ArrayList<>();
    ArrayList<String> batch;

    Picks(Gallery gallery){
        this.gallery=gallery;a=gallery.a;u=a.u;
        view=new FrameLayout(a);
        view.setBackgroundColor(0x780d1025);
        view.setOnClickListener(v->a.closePicks());
        u.pad(view,12,12);
        scroll=new ScrollView(a);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setBackground(u.shape(u.bg,23));
        scroll.setClipToOutline(true);
        view.addView(scroll,new FrameLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT,Gravity.CENTER));
        LinearLayout sheet=u.column();sheet.setClickable(true);u.pad(sheet,13,13,13,15);
        scroll.addView(sheet,new FrameLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT));
        LinearLayout bar=u.line();
        bar.addView(u.single("随机推荐",19,u.ink,true),u.weight(0,WRAP_CONTENT));
        again=u.button("换一批","shuffle",true,v->draw());again.setTextSize(14);u.pad(again,13,0);
        bar.addView(again,u.lp(WRAP_CONTENT,u.d(43)));u.gap(bar,5);
        bar.addView(u.iconBtn("close","关闭随机推荐",u.muted,Color.TRANSPARENT,21,v->a.closePicks()),
                u.lp(u.d(43),u.d(43)));
        sheet.addView(bar,u.lp(MATCH_PARENT,WRAP_CONTENT));
        TextView tip=u.body("从全部表情中随机抽取，长按可分享");
        tip.setTextSize(13);u.pad(tip,1,7,1,13);sheet.addView(tip);
        rows=u.column();sheet.addView(rows,u.lp(MATCH_PARENT,WRAP_CONTENT));
        view.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            if(r-l!=or-ol||b-t!=ob-ot)view.post(()->{
                if(view.isAttachedToWindow())refresh();
            });
        });
        draw();
    }

    void draw(){
        batch=Item.draw(a.items,ThreadLocalRandom.current());
        scroll.scrollTo(0,0);
        refresh();
    }

    void refresh(){
        // Keep the original draw so undo can put a removed card back in its slot.
        ids.clear();
        for(String hash:batch){
            Item item=a.index.get(hash);
            if(item!=null&&!item.trashed())ids.add(hash);
        }
        int width=view.getWidth()>0?view.getWidth():a.main.getWidth();
        int height=view.getHeight()>0?view.getHeight():a.main.getHeight();
        if(width<=0)return;
        boolean wide=width>height&&width>=u.d(590);
        int cols=wide?6:width<u.d(296)?2:3;
        int outer=Math.min(width-u.d(24),u.d(wide?808:512));
        ViewGroup.LayoutParams lp=scroll.getLayoutParams();
        if(lp.width!=outer){lp.width=outer;scroll.setLayoutParams(lp);}
        int size=Math.max(u.d(40),(outer-u.d(26)-u.d(8)*(cols-1))/cols);
        rows.removeAllViews();
        boolean available=gallery.activeCount>0;
        again.setEnabled(available);again.setAlpha(available?1f:.5f);
        if(ids.isEmpty()){
            TextView empty=u.center(u.body(available?"这批已看完，点“换一批”再抽几张":"图库里还没有可推荐的表情"));
            u.pad(empty,0,38);rows.addView(empty,u.lp(MATCH_PARENT,WRAP_CONTENT));return;
        }
        for(int start=0;start<ids.size();start+=cols){
            if(start>0)u.gap(rows,8);
            LinearLayout line=u.line();rows.addView(line,u.lp(MATCH_PARENT,WRAP_CONTENT));
            for(int j=start;j<Math.min(start+cols,ids.size());j++){
                if(j>start)u.gap(line,8);
                Item item=a.index.get(ids.get(j));
                Gallery.Holder cell=gallery.new Holder();
                cell.fill(item,size);
                u.click(cell.card,null,v->a.inspect(item));
                cell.card.setOnLongClickListener(v->{a.share(item,false);return true;});
                line.addView(cell.card,u.lp(size,size+u.d(23)));
            }
        }
    }
}
