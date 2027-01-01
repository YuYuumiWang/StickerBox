package cn.stickerbox.mobile;

import android.content.ContentValues;
import android.database.Cursor;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Random;

final class Item {
    String hash="", ext="", note="", tags="", text="";
    String ownNote, ownTags;
    int ownStar=-1;
    long pc, bytes, time, used, uses, localUntil, remoteUntil;
    int width, height, thumb;
    boolean star, gif, preview, mine, send;
    String searchKey;

    static Item read(Cursor c) {
        Item i=new Item();
        i.hash=c.getString(0); i.ext=c.getString(1); i.pc=c.getLong(2);
        i.bytes=c.getLong(3); i.width=c.getInt(4); i.height=c.getInt(5);
        i.time=c.getLong(6); i.gif=c.getInt(7)!=0; i.preview=c.getInt(8)!=0;
        i.note=c.getString(9); i.tags=c.getString(10); i.text=c.getString(11);
        i.star=c.getInt(12)!=0; i.ownNote=c.getString(13); i.ownTags=c.getString(14);
        i.ownStar=c.getInt(15); i.uses=c.getLong(16); i.used=c.getLong(17);
        i.localUntil=c.getLong(18); i.remoteUntil=c.getLong(19); i.mine=c.getInt(20)!=0;
        i.index();
        return i;
    }
    ContentValues values(){
        ContentValues v=new ContentValues(21);
        v.put("hash",hash); v.put("ext",ext); v.put("pc",pc); v.put("bytes",bytes);
        v.put("w",width); v.put("h",height); v.put("stamp",time); v.put("gif",gif);
        v.put("preview",preview); v.put("note",note); v.put("tags",tags); v.put("caption",text);
        v.put("star",star); v.put("own_note",ownNote); v.put("own_tags",ownTags);
        v.put("own_star",ownStar); v.put("uses",uses); v.put("used",used);
        v.put("local_until",localUntil); v.put("remote_until",remoteUntil); v.put("mine",mine);
        return v;
    }
    void inherit(Item old, boolean same) {
        if(old==null)return;
        ownNote=old.ownNote;
        ownTags=old.ownTags;
        ownStar=old.ownStar;
        uses=old.uses;
        used=old.used;
        localUntil=old.localUntil;
        mine=same && old.mine;
    }
    String title(){return ownNote==null?note:ownNote;}
    String labels(){return ownTags==null?tags:ownTags;}
    boolean favorite(){return ownStar==-1?star:ownStar==1;}
    long until(){
        if(localUntil==0)return remoteUntil;
        return remoteUntil==0?localUntil:Math.min(localUntil,remoteUntil);
    }
    boolean trashed(){return until()>0;}
    boolean expired(){return trashed() && until()<=System.currentTimeMillis();}
    static ArrayList<String> draw(List<Item> all,Random random){
        // Partial Fisher-Yates. Pick from the full library without changing its order.
        ArrayList<String> pool=new ArrayList<>(all.size());
        for(Item i:all)if(!i.trashed())pool.add(i.hash);
        int count=Math.min(6,pool.size());
        for(int i=0;i<count;i++)Collections.swap(pool,i,i+random.nextInt(pool.size()-i));
        return new ArrayList<>(pool.subList(0,count));
    }
    String label(){
        String t=title().trim();
        if(t.isEmpty())t=text.trim();
        if(t.isEmpty())t=labels().trim();
        if(t.isEmpty())t=gif?"动态表情":"未写备注";
        return t.replace('\n',' ').replace('\r',' ');
    }
    static String norm(String x){
        return Normalizer.normalize(x,Normalizer.Form.NFKC).toLowerCase(Locale.ROOT).trim();
    }
    void index(){ searchKey=norm(title()+" "+labels()+" "+text+" "+ext+(gif?" 动图 gif":"")); }
    boolean matches(String[] words){
        for(String word:words)if(!word.isEmpty()&&!searchKey.contains(word))return false;
        return true;
    }
    String mime(){return mime(ext);}
    static String mime(String ext){return "image/"+("jpg".equals(ext)?"jpeg":ext);}
    String filename(){return hash+"."+ext;}
    String displayName(){return "表情匣-"+hash.substring(0,12)+"."+ext;}
    static String size(long n){
        if(n<1024)return n+" B";
        if(n<1024L*1024)return Math.max(1,n/1024)+" KB";
        if(n<1073741824L)return String.format(Locale.ROOT,"%.1f MB",n/1048576.0);
        return String.format(Locale.ROOT,"%.2f GB",n/1073741824.0);
    }
}
