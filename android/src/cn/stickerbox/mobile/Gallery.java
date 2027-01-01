package cn.stickerbox.mobile;

import android.app.AlertDialog;
import android.graphics.*;
import android.text.*;
import android.view.*;
import android.view.inputmethod.EditorInfo;
import android.widget.*;
import java.util.*;
import static android.view.ViewGroup.LayoutParams.*;
import static cn.stickerbox.mobile.MainActivity.*;

final class Gallery {
    final MainActivity a;final Ui u;final int mode;final LinearLayout panel;
    final ArrayList<Item> visible=new ArrayList<>();
    final String[] types={"全部","动图","手机添加","待备注","仅预览"};
    final String[] sorts={"最新优先","常用优先","最早优先","最近使用"};
    final List<TextView> chips=new ArrayList<>();
    int filter,sort,activeCount,cellWidth;
    boolean welcome;
    final TextView amount,random;
    final ImageView more,clear;
    final LinearLayout bars;
    final FrameLayout area;
    final EditText search;
    final GridView grid;
    final Cards adapter=new Cards();
    View empty;
    final Runnable query=()->update(false);

    Gallery(MainActivity a,int mode){
        this.a=a;u=a.u;this.mode=mode;sort=mode==RECENT?3:0;
        panel=u.column();
        LinearLayout top=u.line();u.pad(top,17,8,15,8);
        ImageView logo=u.logo(34);
        if(mode==TRASH){
            top.addView(u.iconBtn("back","返回同步",u.ink,Color.TRANSPARENT,23,v->a.navigate(SYNC)),u.lp(u.d(42),u.d(44)));
        }else{
            LinearLayout.LayoutParams logoLP=u.lp(u.d(34),u.d(34));
            logoLP.setMarginEnd(u.d(10));top.addView(logo,logoLP);
        }
        TextView title=u.single(NAMES[mode],23,u.ink,true);
        top.addView(title);u.gap(top,9);
        amount=u.single("",12.5f,u.muted,false);u.pad(amount,0,0,7,0);
        top.addView(amount,u.weight(0,WRAP_CONTENT));
        random=u.button("随机","shuffle",false,v->a.openPicks());
        random.setTextSize(14);u.pad(random,11,0);
        LinearLayout.LayoutParams randomLP=u.lp(WRAP_CONTENT,u.d(43));
        randomLP.setMarginEnd(u.d(9));top.addView(random,randomLP);
        top.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            if(r-l!=or-ol){
                boolean narrow=r-l<u.d(364)||a.getResources().getConfiguration().fontScale>1.15f;
                logo.setVisibility(narrow?View.GONE:View.VISIBLE);
                u.marked(random,"随机",narrow?null:"shuffle",u.purple,19);
                int room=r-l-u.d(mode==TRASH?156:narrow?200:265);
                title.setMaxWidth(Math.max(u.d(55),room));
            }
        });
        more=u.iconBtn(mode==TRASH?"help":"plus",mode==TRASH?"回收站说明":"添加表情",
                mode==TRASH?u.muted:Color.WHITE,mode==TRASH?u.card:0xff6553e8,23,
                v->{if(mode==TRASH)a.sync.trashHelp();else a.addMenu();});
        top.addView(more,u.lp(u.d(43),u.d(43)));
        panel.addView(top,u.lp(MATCH_PARENT,WRAP_CONTENT));
        bars=u.column();panel.addView(bars,u.lp(MATCH_PARENT,WRAP_CONTENT));
        LinearLayout box=u.line();u.pad(box,15,4,15,0);
        LinearLayout field=u.line();field.setBackground(u.shape(u.card,16));u.pad(field,14,0,4,0);
        field.addView(u.icon("search",u.muted,20),u.lp(u.d(22),u.d(22)));
        search=u.input("搜备注、标签、图中文字",1);search.setBackground(null);u.pad(search,9,0);
        search.setImeOptions(EditorInfo.IME_ACTION_SEARCH|EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        search.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.setOnEditorActionListener((v,action,event)->{a.hideKeyboard();update(false);return true;});
        field.addView(search,u.weight(0,MATCH_PARENT));
        clear=u.iconBtn("close","清除搜索",u.muted,Color.TRANSPARENT,16,v->clearSearch());
        clear.setVisibility(View.GONE);field.addView(clear,u.lp(u.d(42),MATCH_PARENT));
        box.addView(field,u.weight(0,u.d(48)));bars.addView(box,u.lp(MATCH_PARENT,WRAP_CONTENT));
        if(mode!=TRASH){
            LinearLayout row=u.line();u.pad(row,0,4,8,4);
            HorizontalScrollView scroll=new HorizontalScrollView(a);scroll.setHorizontalScrollBarEnabled(false);scroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
            LinearLayout options=u.line();u.pad(options,15,0,8,0);
            for(int j=0;j<types.length;j++){
                int x=j;
                TextView option=u.single(types[j],13,u.muted,false);u.pad(option,13,7);option.setGravity(Gravity.CENTER);
                u.click(option,types[j],v->{filter=x;selectChip();update(false);});
                options.addView(option,u.lp(WRAP_CONTENT,u.d(34)));chips.add(option);u.gap(options,5);
            }
            selectChip();scroll.addView(options);row.addView(scroll,u.weight(0,WRAP_CONTENT));
            ImageView sortBtn=u.iconBtn("sort","排序方式",u.muted,Color.TRANSPARENT,20,v->sortDialog());
            row.addView(sortBtn,u.lp(u.d(45),u.d(45)));bars.addView(row,u.lp(MATCH_PARENT,WRAP_CONTENT));
        }else{
            TextView tip=u.body("每张保留 1 小时，到期后自动清理手机副本。");
            tip.setTextSize(12.5f);u.pad(tip,19,12,19,14);bars.addView(tip);
        }
        area=new FrameLayout(a);panel.addView(area,u.weight(MATCH_PARENT,0));
        grid=new GridView(a);
        grid.setClipToPadding(false);grid.setVerticalSpacing(u.d(9));grid.setHorizontalSpacing(u.d(9));
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setVerticalScrollBarEnabled(false);grid.setSelector(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        grid.setCacheColorHint(Color.TRANSPARENT);grid.setDrawSelectorOnTop(false);u.pad(grid,14,1,14,20);
        area.addView(grid,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        grid.setAdapter(adapter);
        grid.setOnItemClickListener((g,v,p,id)->{if(p<visible.size())a.inspect(visible.get(p));});
        grid.setOnItemLongClickListener((g,v,p,id)->{
            if(mode!=TRASH&&p<visible.size()){a.share(visible.get(p),false);return true;}return false;
        });
        // Changing GridView columns inside onLayout may clear its first row without
        // scheduling the layout that fills it. Recompute after insets have settled.
        grid.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            if(r-l!=or-ol)grid.post(()->{if(grid.isAttachedToWindow()){resize();grid.requestLayout();}});
        });
        resize();
        search.addTextChangedListener(new TextWatcher(){
            @Override public void beforeTextChanged(CharSequence str,int start,int count,int after){}
            @Override public void onTextChanged(CharSequence str,int start,int count,int after){}
            @Override public void afterTextChanged(Editable e){
                clear.setVisibility(e.length()==0?View.GONE:View.VISIBLE);
                a.box.main.removeCallbacks(query);a.box.main.postDelayed(query,90);
            }
        });
    }
    void selectChip(){
        for(int i=0;i<chips.size();i++){
            TextView c=chips.get(i);boolean sel=filter==i;
            c.setSelected(sel);c.setTextColor(sel?u.purple:u.muted);c.setTypeface(Typeface.DEFAULT,sel?Typeface.BOLD:Typeface.NORMAL);
            c.setBackground(u.tap(sel?u.soft:Color.TRANSPARENT,15));
        }
    }
    void sortDialog(){
        new AlertDialog.Builder(a).setTitle("排序方式").setSingleChoiceItems(sorts,sort,(d,i)->{
            sort=i;update(false);d.dismiss();
        }).setNegativeButton("取消",null).show();
    }
    void resize(){
        boolean rail=a.landscape();
        int direction=rail?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL;
        if(bars.getOrientation()!=direction){
            bars.setOrientation(direction);
            bars.setGravity(Gravity.CENTER_VERTICAL);
            for(int i=0;i<bars.getChildCount();i++)
                bars.getChildAt(i).setLayoutParams(rail?u.weight(0,WRAP_CONTENT):u.lp(MATCH_PARENT,WRAP_CONTENT));
            u.pad(bars,0,0,0,rail?5:0);
        }
        int width=grid.getWidth()>0?grid.getWidth():a.getResources().getDisplayMetrics().widthPixels;
        int cols=Math.max(2,Math.min(8,(width-u.d(19))/u.d(99)));
        int next=(width-u.d(28)-u.d(9)*(cols-1))/cols;
        if(next!=cellWidth||grid.getNumColumns()!=cols){
            cellWidth=Math.max(u.d(78),next);
            grid.setNumColumns(cols);adapter.notifyDataSetChanged();
        }
    }
    void dispose(){a.box.main.removeCallbacks(query);}
    void top(){grid.smoothScrollToPosition(0);}
    boolean clearSearch(){
        if(search.length()==0&&!search.isFocused())return false;
        search.setText("");a.hideKeyboard();return true;
    }
    void update(boolean keep){
        a.box.main.removeCallbacks(query);
        int first=keep?grid.getFirstVisiblePosition():0;
        int offset=keep&&grid.getChildCount()>0?grid.getChildAt(0).getTop()-grid.getPaddingTop():0;
        int previous=visible.size();
        String anchor=keep&&first>=0&&first<previous?visible.get(first).hash:null;
        String q=Item.norm(search.getText().toString());
        String[] words=q.split("\\s+");activeCount=0;visible.clear();
        int total=0;
        for(Item i:a.items){
            if(i.expired())continue;
            if(!i.trashed())activeCount++;
            if((mode==TRASH)!=i.trashed())continue;
            if(mode==STARS&&!i.favorite()||mode==RECENT&&i.used==0)continue;
            total++;
            if(filter==1&&!i.gif||filter==2&&!i.mine||filter==3&&!i.title().trim().isEmpty()||filter==4&&!i.preview)continue;
            if(!q.isEmpty()&&!i.matches(words))continue;
            visible.add(i);
        }
        if(mode==TRASH)visible.sort((a,b)->Long.compare(a.until(),b.until()));
        else if(sort==1)visible.sort((x,y)->Long.compare(y.uses,x.uses));
        else if(sort==2)Collections.reverse(visible);
        else if(sort==3)visible.sort((x,y)->Long.compare(y.used,x.used));
        welcome=mode==HOME&&activeCount==0&&total==0;
        bars.setVisibility(welcome?View.GONE:View.VISIBLE);
        more.setVisibility(welcome?View.GONE:View.VISIBLE);
        random.setVisibility(mode==TRASH||activeCount==0?View.GONE:View.VISIBLE);
        amount.setText(welcome?"":String.format(Locale.CHINA,"%,d 张",visible.size()));
        adapter.notifyDataSetChanged();
        if(empty!=null){area.removeView(empty);empty=null;}
        grid.setVisibility(visible.isEmpty()?View.GONE:View.VISIBLE);
        if(visible.isEmpty()){
            empty=placeholder(q);area.addView(empty,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
        }else{
            // Hold the screen position on deletion, undo and sort-key changes.
            // A changed first card may now be at the very top of "recent".
            // Follow the old item only after a larger import.
            if(anchor!=null&&visible.size()-previous>=Math.max(2,grid.getNumColumns()))
                for(int j=0;j<visible.size();j++)if(anchor.equals(visible.get(j).hash)){first=j;break;}
            int pos=Math.max(0,Math.min(first,visible.size()-1));
            grid.setSelectionFromTop(pos,offset);
        }
    }
    View placeholder(String q){
        ScrollView holder=new ScrollView(a);holder.setFillViewport(true);holder.setVerticalScrollBarEnabled(false);
        LinearLayout group=u.column();group.setGravity(Gravity.CENTER);
        u.pad(group,22,15,22,25);
        holder.addView(group,new ScrollView.LayoutParams(MATCH_PARENT,WRAP_CONTENT));
        LinearLayout inside=u.column();inside.setGravity(Gravity.CENTER_HORIZONTAL);
        int width=Math.max(1,Math.min(u.d(344),a.getResources().getDisplayMetrics().widthPixels-u.d(56)));
        group.addView(inside,u.lp(width,WRAP_CONTENT));
        if(welcome){
            inside.addView(u.artwork(),u.lp(MATCH_PARENT,u.d(155)));u.gap(inside,14);
            inside.addView(u.center(u.title("把表情带在身边")));u.gap(inside,11);
            TextView note=u.body("从电脑导入已有的表情和备注，\n也可以先从手机选几张喜欢的图片。");
            note.setGravity(Gravity.CENTER);inside.addView(note);u.gap(inside,28);
            inside.addView(u.button("导入电脑图库","computer",true,v->a.choosePack()),u.lp(MATCH_PARENT,u.d(54)));u.gap(inside,11);
            inside.addView(u.button("从手机添加","picture",false,v->a.chooseImages()),u.lp(MATCH_PARENT,u.d(54)));u.gap(inside,9);
            TextView help=u.button("怎么从电脑导入？",null,Color.TRANSPARENT,u.muted,v->a.sync.help());help.setTextSize(13);
            inside.addView(help);
        }else{
            boolean filtered=!q.isEmpty()||filter>0;
            String glyph=filtered?"search":mode==STARS?"star":mode==TRASH?"trash":"time";
            ImageView image=u.icon(glyph,u.purple,36);image.setBackground(u.shape(u.soft,28));
            inside.addView(image,u.lp(u.d(76),u.d(76)));u.gap(inside,17);
            String title=filtered?"没有匹配的表情":mode==STARS?"还没有星标":mode==TRASH?"回收站为空":"还没有使用记录";
            String sub=filtered?"试试更短的关键词，或切换分类。":mode==STARS?"点开表情后轻触星标，常用的会留在这里。":mode==TRASH?"移除的表情可在 1 小时内恢复。":"分享、复制或保存过的表情会显示在这里。";
            inside.addView(u.center(u.text(title,18,u.ink,true)));u.gap(inside,8);
            TextView body=u.body(sub);body.setGravity(Gravity.CENTER);inside.addView(body);
            if(filtered||mode!=TRASH){
                u.gap(inside,20);
                inside.addView(u.button(filtered?"清除筛选":"去图库看看",null,false,v->{
                    if(filtered){filter=0;selectChip();clearSearch();update(false);}else a.navigate(HOME);
                }));
            }
        }
        return holder;
    }
    void tick(){
        for(int n=0;n<grid.getChildCount();n++){
            Object tag=grid.getChildAt(n).getTag();
            if(tag instanceof Holder){
                Holder cell=(Holder)tag;
                if(cell.item!=null)cell.caption.setText(left(cell.item));
            }
        }
    }
    static String left(Item i){
        long s=Math.max(0,(i.until()-System.currentTimeMillis()+999)/1000);
        if(s==0)return "已到期";
        return String.format(Locale.ROOT,"剩余 %02d:%02d",s/60,s%60);
    }
    final class Holder{
        final LinearLayout card=u.column();
        final FrameLayout frame=new FrameLayout(a);
        final ImageView thumb=new ImageView(a);
        final TextView caption=u.single("",11.5f,u.ink,false);
        final TextView badge=u.single("",9.5f,0xffffffff,true);
        final ImageView star=u.icon("starOn",0xffffb12a,14);
        Item item;
        Holder(){
            card.setBackground(u.tap(u.card,16));card.setClipToOutline(true);
            card.addView(frame,u.lp(MATCH_PARENT,u.d(100)));
            thumb.setScaleType(ImageView.ScaleType.FIT_CENTER);u.pad(thumb,6,7,6,3);
            frame.addView(thumb,new FrameLayout.LayoutParams(MATCH_PARENT,MATCH_PARENT));
            badge.setBackground(u.shape(0xc4313348,6));u.pad(badge,5,2);
            FrameLayout.LayoutParams badgeLP=new FrameLayout.LayoutParams(WRAP_CONTENT,WRAP_CONTENT,Gravity.START|Gravity.BOTTOM);
            badgeLP.setMargins(u.d(6),0,0,u.d(4));frame.addView(badge,badgeLP);
            star.setBackground(u.shape(0xf7ffffff,11));
            FrameLayout.LayoutParams starLP=new FrameLayout.LayoutParams(u.d(22),u.d(22),Gravity.TOP|Gravity.END);
            starLP.setMargins(0,u.d(5),u.d(5),0);frame.addView(star,starLP);
            caption.setGravity(Gravity.CENTER);u.pad(caption,7,0,7,6);
            card.addView(caption,u.lp(MATCH_PARENT,u.d(26)));card.setTag(this);
        }
        void bind(Item i){
            int height=cellWidth+u.d(23);
            // Keep GridView's private recycling flags, notably forceAdd for the measured first cell.
            ViewGroup.LayoutParams layout=card.getLayoutParams();
            if(layout==null)card.setLayoutParams(new AbsListView.LayoutParams(MATCH_PARENT,height));
            else if(layout.height!=height){layout.height=height;frame.forceLayout();card.forceLayout();}
            fill(i,cellWidth);
        }
        void fill(Item i,int size){
            item=i;
            frame.getLayoutParams().height=size-u.d(3);
            badge.setVisibility(i.gif||i.preview?View.VISIBLE:View.GONE);
            badge.setText(i.gif?"gif".equals(i.ext)?"GIF":"动图":"预览");
            star.setVisibility(i.favorite()?View.VISIBLE:View.GONE);
            caption.setText(mode==TRASH?left(i):i.label());
            caption.setTextColor(mode==TRASH?u.red:u.muted);
            card.setContentDescription(i.label()+(i.gif?"，动图":"")+(i.favorite()?"，已收藏":"")+(mode==TRASH?"，"+left(i):""));
            Media.thumbnail(a.box,i,thumb,size);
        }
    }
    final class Cards extends BaseAdapter{
        @Override public int getCount(){return visible.size();}
        @Override public Item getItem(int pos){return visible.get(pos);}
        @Override public long getItemId(int pos){return Long.parseLong(getItem(pos).hash.substring(0,15),16);}
        @Override public boolean hasStableIds(){return true;}
        @Override public View getView(int pos,View convert,ViewGroup parent){
            Holder cell=convert==null?new Holder():(Holder)convert.getTag();cell.bind(getItem(pos));return cell.card;
        }
    }
}
