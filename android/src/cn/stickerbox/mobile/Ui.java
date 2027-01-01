package cn.stickerbox.mobile;

import android.app.Activity;
import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.util.Locale;
import static android.view.ViewGroup.LayoutParams.*;

final class Ui {
    final Activity a;
    final boolean dark;
    final int bg,card,ink,muted,purple,soft,faint,border,red,redSoft,gold;
    Ui(Activity a){
        this.a=a;dark=(a.getResources().getConfiguration().uiMode&Configuration.UI_MODE_NIGHT_MASK)==Configuration.UI_MODE_NIGHT_YES;
        bg=dark?0xff13141c:0xfff6f7fb;
        card=dark?0xff20222f:0xffffffff;
        ink=dark?0xfff1f1fb:0xff20223b;
        muted=dark?0xffafb2c9:0xff696d87;
        purple=dark?0xffb6a9ff:0xff604de2;
        soft=dark?0xff353050:0xffece9ff;
        faint=dark?0xff292b3a:0xfff1f2f8;
        border=dark?0xff343747:0xffe7e9f3;
        red=dark?0xffff99aa:0xffc03e58;
        redSoft=dark?0xff412834:0xffffedf0;
        gold=dark?0xffffcc70:0xffd8861d;
    }
    int d(float dp){return Math.round(dp*a.getResources().getDisplayMetrics().density);}
    LinearLayout line(){return linear(false);}
    LinearLayout column(){return linear(true);}
    LinearLayout linear(boolean vertical){
        LinearLayout v=new LinearLayout(a);
        v.setOrientation(vertical?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL);
        v.setGravity(vertical?Gravity.START:Gravity.CENTER_VERTICAL);
        return v;
    }
    void pad(View v,int x,int y){v.setPadding(d(x),d(y),d(x),d(y));}
    void pad(View v,int l,int t,int r,int b){v.setPadding(d(l),d(t),d(r),d(b));}
    LinearLayout.LayoutParams lp(int w,int h){return new LinearLayout.LayoutParams(w,h);}
    LinearLayout.LayoutParams weight(int w,int h){return new LinearLayout.LayoutParams(w,h,1);}
    void gap(LinearLayout parent,int size){
        View spacer=new Space(a);
        parent.addView(spacer,parent.getOrientation()==LinearLayout.VERTICAL?lp(1,d(size)):lp(d(size),1));
    }
    void fill(LinearLayout parent){parent.addView(new Space(a),weight(0,0));}
    TextView text(CharSequence s,float size,int color,boolean bold){
        TextView t=new TextView(a);
        t.setText(s);t.setTextSize(size);t.setTextColor(color);
        t.setIncludeFontPadding(false);t.setGravity(Gravity.CENTER_VERTICAL);
        if(bold)t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL),Typeface.BOLD);
        return t;
    }
    TextView single(String s,float size,int color,boolean bold){
        TextView t=text(s,size,color,bold);t.setSingleLine(true);t.setEllipsize(TextUtils.TruncateAt.END);return t;
    }
    TextView center(TextView v){v.setGravity(Gravity.CENTER);return v;}
    void marked(TextView label,String title,String icon,int fg,int size){
        if(icon==null){label.setText(title);return;}
        Mark m=new Mark(icon,fg,d(size));
        m.setBounds(0,0,d(size),d(size));
        SpannableString t=new SpannableString("\uFFFC\u2002"+title);
        t.setSpan(new android.text.style.ImageSpan(m){
            @Override public void draw(Canvas c,CharSequence text,int start,int end,float x,int top,int y,int bottom,Paint paint){
                c.save();c.translate(x,(top+bottom-d(size))*.5f);m.draw(c);c.restore();
            }
        },0,1,Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        label.setText(t);
    }
    TextView body(String s){
        TextView v=text(s,14,muted,false);v.setLineSpacing(d(3),1);return v;
    }
    TextView title(String s){return text(s,23,ink,true);}
    GradientDrawable shape(int color,float radius){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(d(radius));return g;
    }
    GradientDrawable grad(int from,int to,int radius){
        GradientDrawable g=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{from,to});
        g.setCornerRadius(d(radius));return g;
    }
    Drawable tap(int color,int radius){return ripple(shape(color,radius),radius);}
    Drawable ripple(Drawable content,int radius){
        return new RippleDrawable(ColorStateList.valueOf(dark?0x35ffffff:0x226353d8),content,shape(Color.WHITE,radius));
    }
    void click(View v,String description,View.OnClickListener listener){
        v.setOnClickListener(listener);v.setFocusable(true);if(description!=null)v.setContentDescription(description);
    }
    ImageView icon(String type,int color,int size){
        ImageView v=new ImageView(a);v.setScaleType(ImageView.ScaleType.CENTER_INSIDE);
        v.setImageDrawable(new Mark(type,color,d(size)));
        v.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return v;
    }
    ImageView iconBtn(String type,String desc,int color,int bg,int size,View.OnClickListener listener){
        ImageView b=icon(type,color,size);
        b.setBackground(tap(bg,15));
        b.setMinimumWidth(d(44));b.setMinimumHeight(d(44));
        b.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);click(b,desc,listener);return b;
    }
    TextView button(String title,String mark,boolean primary,View.OnClickListener click){
        return button(title,mark,primary?0xff6250e1:soft,primary?0xffffffff:purple,click);
    }
    TextView button(String title,String mark,int background,int fg,View.OnClickListener click){
        TextView b=single(title,15,fg,true);
        b.setGravity(Gravity.CENTER);b.setMinHeight(d(50));pad(b,15,9);
        b.setBackground(tap(background,16));
        marked(b,title,mark,fg,19);
        click(b,title,click);return b;
    }
    LinearLayout linkedRow(String mark,String title,String desc,View.OnClickListener listener){
        LinearLayout row=line();pad(row,14,13);row.setMinimumHeight(d(68));
        row.setBackground(tap(card,18));
        ImageView lead=icon(mark,purple,21);lead.setBackground(shape(soft,12));
        row.addView(lead,lp(d(40),d(40)));gap(row,12);
        LinearLayout texts=column();row.addView(texts,weight(0,WRAP_CONTENT));
        texts.addView(text(title,15,ink,true));
        if(desc!=null&&!desc.isEmpty()){
            gap(texts,4);TextView sub=text(desc,12,muted,false);sub.setLineSpacing(d(2),1);texts.addView(sub);
        }
        gap(row,5);
        row.addView(icon("right",muted,17),lp(d(18),d(28)));
        click(row,desc==null?title:title+"，"+desc,listener);return row;
    }
    EditText input(String hint,int lines){
        EditText e=new EditText(a);e.setTextColor(ink);e.setHintTextColor(muted);e.setTextSize(15);
        e.setHint(hint);e.setBackground(shape(faint,13));pad(e,14,12);
        if(lines==1)e.setSingleLine(true);
        else{e.setMinLines(lines);e.setMaxLines(lines+2);e.setGravity(Gravity.TOP);}
        return e;
    }
    ImageView logo(int size){
        ImageView img=new ImageView(a);img.setImageResource(R.drawable.cat);
        img.setBackground(grad(0xff8875ff,0xff5441d8,Math.round(size*.31f)));
        img.setScaleType(ImageView.ScaleType.FIT_CENTER);return img;
    }
    View artwork(){
        return new View(a){
            final Drawable cat=a.getDrawable(R.drawable.cat);
            @Override protected void onDraw(Canvas c){
                super.onDraw(c);
                float s=Math.min(getWidth()/260f,getHeight()/158f);
                c.translate(getWidth()/2f,getHeight()/2f);c.scale(s,s);
                Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
                p.setColor(soft);c.drawOval(-102,48,102,65,p);
                int[] colors={0xffffdbbb,0xffa3e6d7};
                for(int i=0;i<2;i++){
                    int sign=i==0?-1:1;c.save();c.translate(45*sign,6);c.rotate(16*sign);
                    p.setColor(card);c.drawRoundRect(-40,-45,40,45,17,17,p);
                    p.setColor(colors[i]);c.drawRoundRect(-35,-40,35,40,13,13,p);
                    p.setColor(i==0?0xffc46147:0xff2c917f);
                    c.drawCircle(5*sign,-3,3,p);c.drawCircle(21*sign,-3,3,p);
                    p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(3);p.setStrokeCap(Paint.Cap.ROUND);
                    c.drawArc(13*sign-8,1,13*sign+8,13,17,146,false,p);p.setStyle(Paint.Style.FILL);c.restore();
                }
                c.save();c.translate(0,-5);c.rotate(-5);p.setColor(card);c.drawRoundRect(-50,-53,50,54,23,23,p);
                p.setShader(new LinearGradient(-35,-50,20,47,0xff8c79ff,0xff5842df,Shader.TileMode.CLAMP));
                c.drawRoundRect(-45,-48,45,49,19,19,p);p.setShader(null);
                cat.setBounds(-52,-53,52,51);cat.draw(c);c.restore();
                for(int k=0;k<3;k++){
                    float x=new float[]{-91,84,107}[k],y=new float[]{-44,-56,7}[k];
                    c.save();c.translate(x,y);c.scale(k==1?.9f:.64f,k==1?.9f:.64f);
                    p.setColor(k==1?0xffffb532:purple);
                    Path star=new Path();
                    star.moveTo(0,-11);star.quadTo(1,-1,10,0);star.quadTo(1,1,0,11);star.quadTo(-1,1,-10,0);star.quadTo(-1,-1,0,-11);
                    c.drawPath(star,p);c.restore();
                }
            }
        };
    }

    static class Mark extends Drawable{
        final String name;final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);final int length;
        Mark(String name,int color,int length){
            this.name=name;this.length=length;p.setColor(color);
            p.setStyle(Paint.Style.STROKE);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);p.setStrokeWidth(1.85f);
        }
        @Override public int getIntrinsicWidth(){return length;}
        @Override public int getIntrinsicHeight(){return length;}
        @Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
        @Override public void setAlpha(int alpha){p.setAlpha(alpha);}
        @Override public void setColorFilter(ColorFilter colorFilter){p.setColorFilter(colorFilter);}
        void line(Canvas c,float... v){
            Path l=new Path();l.moveTo(v[0],v[1]);for(int j=2;j<v.length;j+=2)l.lineTo(v[j],v[j+1]);c.drawPath(l,p);
        }
        void rect(Canvas c,float l,float t,float r,float b,float radius){c.drawRoundRect(l,t,r,b,radius,radius,p);}
        @Override public void draw(Canvas c){
            Rect b=getBounds();c.save();c.translate(b.left,b.top);c.scale(b.width()/24f,b.height()/24f);
            p.setStyle(Paint.Style.STROKE);
            switch(name){
                case "grid":for(int x:new int[]{3,13})for(int y:new int[]{3,13})rect(c,x,y,x+7.5f,y+7.5f,2.3f);break;
                case "starOn":case "star":{
                    Path s=new Path();for(int n=0;n<10;n++){
                        double angle=n*Math.PI/5-Math.PI/2,r=n%2==0?10:5.3;
                        float x=12+(float)(Math.cos(angle)*r),y=12.6f+(float)(Math.sin(angle)*r);
                        if(n==0)s.moveTo(x,y);else s.lineTo(x,y);
                    }s.close();if("starOn".equals(name))p.setStyle(Paint.Style.FILL_AND_STROKE);c.drawPath(s,p);break;
                }
                case "time":c.drawCircle(12,12,9,p);line(c,12,6.8f,12,12,15.8f,14.1f);break;
                case "sync":c.drawArc(3,3,21,21,204,135,false,p);c.drawArc(3,3,21,21,24,135,false,p);
                    line(c,20.5f,3.8f,20.5f,9,15.4f,9);line(c,3.5f,20.2f,3.5f,15,8.6f,15);break;
                case "plus":line(c,5,12,19,12);line(c,12,5,12,19);break;
                case "search":c.drawCircle(10.3f,10.3f,7.1f,p);line(c,15.6f,15.6f,21,21);break;
                case "close":line(c,6,6,18,18);line(c,6,18,18,6);break;
                case "sort":line(c,7,20,7,4,3,8);line(c,17,4,17,20,21,16);break;
                case "shuffle":
                    line(c,3,6,6,6,9,9);line(c,14,15,17,18,21,18);
                    line(c,3,18,6,18,17,6,21,6);line(c,18,3,21,6,18,9);line(c,18,15,21,18,18,21);break;
                case "right":line(c,9,6,15,12,9,18);break;
                case "left":line(c,15,6,9,12,15,18);break;
                case "back":line(c,10,5,3,12,10,19);line(c,3,12,21,12);break;
                case "computer":rect(c,2,3,22,17,2.5f);line(c,12,17,12,21);line(c,7,21,17,21);break;
                case "phone":rect(c,5,2,19,22,3);line(c,10,18.5f,14,18.5f);break;
                case "download":line(c,12,3,12,15);line(c,7,10,12,15,17,10);line(c,3,15,3,20,21,20,21,15);break;
                case "picture":rect(c,3,3,21,21,4);c.drawCircle(8,8,1.4f,p);line(c,3.7f,17,9,12.6f,12,15,16,11,21,15.6f);break;
                case "folder":line(c,2.5f,6,2.5f,19,21.5f,19,21.5f,7,12,7,10,4.4f,2.5f,4.4f,2.5f,6);break;
                case "share":c.drawCircle(18,5,2.8f,p);c.drawCircle(5,12,2.8f,p);c.drawCircle(18,19,2.8f,p);
                    line(c,7.5f,10.7f,15.5f,6.4f);line(c,7.5f,13.3f,15.5f,17.7f);break;
                case "send":line(c,2.6f,10.6f,21,3,14,21,10.2f,13.9f,2.6f,10.6f);line(c,10.2f,13.9f,21,3);break;
                case "trash":line(c,3,6,21,6);line(c,5,6,6.5f,21,17.5f,21,19,6);line(c,9,6,9,3,15,3,15,6);
                    line(c,10,10,10,17);line(c,14,10,14,17);break;
                case "edit":line(c,3,21,4,16,16.6f,3.4f,20.6f,7.4f,8,20,3,21);line(c,14,6,18,10);break;
                case "check":line(c,4,12,9,17,20,6);break;
                case "shield":line(c,12,2,20,5,20,13,17,18,12,22,7,18,4,13,4,5,12,2);line(c,8,11,11,14,16,9);break;
                case "copy":rect(c,8,8,21,21,3);line(c,4.5f,16,3,15,3,4,4,3,15,3,16,4.5f);break;
                case "help":c.drawCircle(12,12,9,p);c.drawArc(9,7,15,12,180,180,false,p);line(c,15,9.5f,12,13);c.drawPoint(12,16.5f,p);break;
                case "more":p.setStrokeWidth(3.2f);for(int x:new int[]{5,12,19})c.drawPoint(x,12,p);break;
                default:c.drawCircle(12,12,8,p);
            }
            c.restore();
        }
    }
}
