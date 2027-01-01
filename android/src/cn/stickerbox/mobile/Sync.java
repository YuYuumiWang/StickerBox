package cn.stickerbox.mobile;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.text.InputFilter;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.text.SimpleDateFormat;
import static android.view.ViewGroup.LayoutParams.*;

final class Sync {
    final MainActivity a;final Ui u;
    ScrollView current;
    Status status=new Status();
    static final class Status {
        long last,rev,check,days=7;
        String folder="";
        static Status read(Catalog db){
            Status s=new Status();s.last=db.number("last");s.rev=db.number("rev");
            s.days=Long.parseLong(db.get("days","7"));s.check=db.number("check");s.folder=db.get("folder","");
            return s;
        }
    }
    Sync(MainActivity activity){a=activity;u=a.u;}
    static String date(long ms){return ms<=0?"尚未同步":new SimpleDateFormat("MM 月 dd 日 HH:mm",Locale.CHINA).format(new Date(ms));}
    void refreshPage(){
        if(current==null||a.page!=MainActivity.SYNC||current.getParent()==null)return;
        int y=current.getScrollY();
        a.showPage();ScrollView next=current;
        next.post(()->next.scrollTo(0,y));
    }
    View page(){
        boolean linked=status.rev>0;
        int active=0,removed=0,local=0,pc=0,unpaired=0;long bytes=0;
        for(Item i:a.items){
            if(i.expired())continue;
            if(i.trashed())removed++;
            else{active++;if(i.mine)local++;if(i.pc>0)pc++;if(Carry.wanted(i))unpaired++;}
            bytes+=i.bytes;
        }
        LinearLayout panel=u.column();LinearLayout header=u.line();
        u.pad(header,18,9,14,9);header.addView(u.title("同步与管理"),u.weight(0,WRAP_CONTENT));
        header.addView(u.iconBtn("help","使用帮助",u.purple,u.card,22,v->help()),u.lp(u.d(44),u.d(44)));
        panel.addView(header,u.lp(MATCH_PARENT,WRAP_CONTENT));
        current=new ScrollView(a);current.setVerticalScrollBarEnabled(false);
        panel.addView(current,u.weight(MATCH_PARENT,0));
        LinearLayout body=u.column();u.pad(body,15,4,15,23);
        current.addView(body,new ScrollView.LayoutParams(MATCH_PARENT,WRAP_CONTENT));
        LinearLayout hero=u.column();u.pad(hero,18,18);
        hero.setBackground(u.grad(0xff7160eb,0xff5141cc,23));
        LinearLayout title=u.line();
        ImageView screen=u.icon("computer",Color.WHITE,24);screen.setBackground(u.shape(0x29ffffff,14));
        title.addView(screen,u.lp(u.d(44),u.d(44)));u.gap(title,12);
        LinearLayout texts=u.column();title.addView(texts,u.weight(0,WRAP_CONTENT));
        texts.addView(u.text(linked?"电脑图库已配对":"连接电脑图库",18,Color.WHITE,true));u.gap(texts,4);
        texts.addView(u.text(linked?"上次导入  "+date(status.last):"离线传输 · 只需首次输入配对码",12,0xffeeebff,false));
        hero.addView(title,u.lp(MATCH_PARENT,WRAP_CONTENT));u.gap(hero,18);
        hero.addView(u.button(linked?"导入同步包":"选择电脑图库包","download",Color.WHITE,0xff5542d7,v->a.choosePack()),u.lp(MATCH_PARENT,u.d(49)));
        if(linked&&!status.folder.isEmpty()){
            u.gap(hero,7);hero.addView(u.button("立即检查更新","sync",0x22ffffff,Color.WHITE,v->check(false)),u.lp(MATCH_PARENT,u.d(46)));
        }
        body.addView(hero,u.lp(MATCH_PARENT,WRAP_CONTENT));
        section(body,"手机图库");
        LinearLayout stats=u.line();u.pad(stats,7,15);stats.setBackground(u.shape(u.card,18));
        stat(stats,"全部表情",String.format(Locale.CHINA,"%,d",active));stat(stats,"来自电脑",String.format(Locale.CHINA,"%,d",pc));
        stat(stats,"原图大小",Item.size(bytes));body.addView(stats,u.lp(MATCH_PARENT,WRAP_CONTENT));u.gap(body,9);
        body.addView(u.linkedRow("picture","从手机添加","已在手机上添加 "+local+" 张",v->a.chooseImages()));u.gap(body,9);
        int available=unpaired;
        body.addView(u.linkedRow("send","把新图带回电脑",!linked?"先导入电脑图库，与电脑配对":available>0?available+" 张手机新图 · 生成加密包":"暂时没有待传的新图",v->offerReturn(available)));u.gap(body,9);
        body.addView(u.linkedRow("trash","回收站","共 "+removed+" 张 · 移除后保留 1 小时",v->a.navigate(MainActivity.TRASH)));
        section(body,"定期同步");
        boolean bound=!status.folder.isEmpty();
        body.addView(u.linkedRow("folder","同步文件夹",!linked?"请先导入一份完整图库":bound?"已授权 · 上次检查 "+(status.check==0?"暂无":date(status.check)):"选择手机上用于接收更新包的文件夹",v->folderOptions()));
        if(bound){
            u.gap(body,9);String label=status.days==0?"仅手动":status.days==1?"每天":"每周";
            body.addView(u.linkedRow("time","检查频率",label+(status.days>0?" · 打开应用时检查":""),v->frequency()));
        }
        TextView note=u.body("把电脑生成的 ZIP 传到手机。选择文件夹后，表情匣会在打开时定期检查并提示导入。对已有电脑表情的修改只保存在手机。");
        note.setTextSize(12);u.pad(note,7,11);body.addView(note);
        section(body,"帮助");
        body.addView(u.linkedRow("help","同步和使用说明","首次导入、增量更新、分享原图",v->help()));
        u.gap(body,16);
        TextView version=u.text("表情匣  1.1.0    ·    本地存储，无需联网",12,u.muted,false);
        version.setGravity(Gravity.CENTER);body.addView(version,u.lp(MATCH_PARENT,WRAP_CONTENT));
        return panel;
    }
    void offerReturn(int count){
        if(status.rev==0){help();return;}
        if(count==0){a.say("没有新图。可先从手机添加图片。");return;}
        new AlertDialog.Builder(a).setTitle("把新图带回电脑")
            .setMessage("将 "+count+" 张尚未和电脑同步过的手机图片打成加密包，附带它们的备注、标签和星标。\n\n用数据线把 ZIP 传回电脑，在“手机同步助手”点“接收手机新增”。电脑已有图片保持原样。")
            .setNegativeButton("取消",null).setPositiveButton("选择保存位置",(d,w)->{
                String stamp=new SimpleDateFormat("yyyyMMdd-HHmm",Locale.ROOT).format(new Date());
                a.launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/zip").putExtra(Intent.EXTRA_TITLE,"表情匣-手机新增-"+stamp+".zip"),MainActivity.CARRY);
            }).show();
    }
    void writeReturn(Uri output){
        a.task("正在导出手机新图",true,p->Carry.write(a.box.db,output,p),
            count->a.warn("已导出 "+count+" 张新图","将 ZIP 传回电脑，打开“手机同步助手”选择“接收手机新增”。在电脑添加后再生成增量更新给手机，已同步的图片就会移出待传列表。"),
            error->a.warn("导出未完成",Transfer.message(error)+" 请勿使用未完成的文件。"));
    }
    void stat(LinearLayout row,String name,String value){
        LinearLayout block=u.column();block.setGravity(Gravity.CENTER);
        TextView number=u.center(u.single(value,16,u.ink,true));
        number.setAutoSizeTextTypeUniformWithConfiguration(11,16,1,android.util.TypedValue.COMPLEX_UNIT_SP);
        block.addView(number,u.lp(MATCH_PARENT,u.d(24)));u.gap(block,5);
        block.addView(u.center(u.text(name,12,u.muted,false)));row.addView(block,u.weight(0,WRAP_CONTENT));
    }
    void section(LinearLayout body,String s){
        TextView label=u.text(s,14,u.ink,true);u.pad(label,5,18,5,9);body.addView(label);
    }
    void help(){
        a.warn("使用表情匣","首次导入\n在电脑的“表情匣手机版”文件夹中打开“手机同步助手”，查看 12 位配对码。将完整图库 ZIP 传到手机，无需解压。选择该文件，输入配对码后导入。"
            +"\n\n以后更新\n在电脑生成增量包，传到手机后选择“导入同步包”。也可以设置专用文件夹，每周打开时检查。若电脑重新生成了完整图库，请先导入新的完整包。"
            +"\n\n使用表情\n点开大图左右切换，轻触图片可放大。长按网格直接分享。QQ 不支持粘贴时，可选择“发给 QQ”或保存原文件。"
            +"\n\n随机推荐\n点右上角的“随机”，从整个图库等概率抽取 6 张，不含回收站。点“换一批”重新抽取，关闭后返回原位置。"
            +"\n\n手机新图\n在同步页点“把新图带回电脑”。将生成的 ZIP 复制回电脑，在同步助手中接收，再给手机导入电脑的增量更新。电脑已有图片的手机备注、星标和移除状态仅在本机生效。"
            +"\n\n本机内容\n清除应用数据或卸载会移除手机里的图库和编辑记录，请先另存只在手机上的图片。");
    }
    void trashHelp(){
        a.warn("回收站","在详情页连续两次点移除，只会移除表情匣内的手机副本。1 小时内可点恢复，到期后不再允许恢复。系统省电或关机时，文件清理可能在下次打开时完成。"
                +"\n\n从电脑同步来的删除以电脑的原始截止时间为准。在电脑恢复后，请再传一次更新包。"
                +"\n\n在手机单独移除过的电脑表情，不会随增量包重新出现。可在手动导入完整包时选择重新接收。");
    }
    void folderOptions(){
        if(status.rev==0){help();return;}
        if(status.folder.isEmpty()){pickTree();return;}
        new AlertDialog.Builder(a).setTitle("同步文件夹").setItems(new String[]{"检查更新","更换文件夹","停止检查并取消授权"},(d,n)->{
            if(n==0)check(false);
            if(n==1)pickTree();
            if(n==2){
                String prev=status.folder;
                a.write(()->{a.box.db.set("folder","");a.box.db.set("check",0);Folders.forget(a,prev);});
            }
        }).setNegativeButton("取消",null).show();
    }
    void pickTree(){
        a.launch(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION|Intent.FLAG_GRANT_PREFIX_URI_PERMISSION),MainActivity.TREE);
    }
    void bind(Uri uri){
        String prev=status.folder;
        a.task("正在设置文件夹",false,progress->{
            Folders.remember(a,uri);a.box.db.set("folder",uri.toString());a.box.db.set("check",0);
            if(!prev.equals(uri.toString()))Folders.forget(a,prev);
            return uri.toString();
        },v->{status.folder=v;a.refresh();check(false);},null);
    }
    void frequency(){
        String[] labels={"每周检查","每天检查","仅手动检查"};
        new AlertDialog.Builder(a).setTitle("打开应用时").setSingleChoiceItems(labels,status.days==7?0:status.days==1?1:2,(d,n)->{
            long value=n==0?7:n==1?1:0;
            a.write(()->a.box.db.set("days",value));d.dismiss();
        }).setNegativeButton("取消",null).show();
    }
    void auto(){
        if(status.rev==0||status.folder.isEmpty()||a.busyView!=null||status.days==0)return;
        long now=System.currentTimeMillis();
        if(now>=status.check&&now-status.check<status.days*Folders.DAY)return;
        check(true);
    }
    void check(boolean auto){
        String folder=status.folder;
        a.task("正在检查同步文件夹",false,progress->{
            Transfer.Plan p=Folders.newest(a.box.db,folder);
            a.box.db.set("check",System.currentTimeMillis());
            return p;
        },plan->{
            a.refresh();
            if(plan!=null)confirm(plan);
            else if(!auto)a.say("已是文件夹里的最新版本");
        },e->{
            if(auto)a.say("未能检查更新，请在同步页检查文件夹。");
            else a.warn("检查未完成",Transfer.message(e));
        });
    }
    void inspect(Uri uri,String code){
        a.task("正在核对同步包",false,p->Transfer.inspect(a.box.db,uri,code),this::confirm,err->{
            if(err instanceof Transfer.CodeRequired)code(uri,false);
            else if(code!=null&&err.getMessage()!=null&&err.getMessage().contains("配对码"))code(uri,true);
            else a.warn("没有导入",Transfer.message(err));
        });
    }
    void code(Uri uri,boolean retry){
        LinearLayout body=u.column();u.pad(body,24,8,24,2);
        body.addView(u.body("打开电脑上的“手机同步助手”，输入显示的 12 位配对码。下次同步无需重复输入。"));
        u.gap(body,13);
        EditText input=u.input("输入配对码",1);
        input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS|InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        input.setSaveEnabled(false);input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setFilters(new InputFilter[]{new InputFilter.AllCaps(),new InputFilter.LengthFilter(24)});
        input.setLetterSpacing(.08f);
        body.addView(input,u.lp(MATCH_PARENT,WRAP_CONTENT));
        if(retry){u.gap(body,9);body.addView(u.text("配对码不正确或文件已损坏，请再核对一次。",13,u.red,false));}
        AlertDialog d=new AlertDialog.Builder(a).setTitle("与电脑配对").setView(body)
                .setPositiveButton("继续",null).setNegativeButton("取消",null).create();
        d.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        d.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE);
        input.requestFocus();d.show();
        d.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener(v->{
            String entered=input.getText().toString().replaceAll("[\\s-]","").toUpperCase(Locale.ROOT);
            if(!entered.matches("[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{12}")){input.setError("请输入 12 位配对码");return;}
            input.setText("");d.dismiss();inspect(uri,entered);
        });
    }
    void confirm(Transfer.Plan p){
        if(a.isFinishing()||a.isDestroyed()){p.discard();return;}
        LinearLayout body=u.column();u.pad(body,24,7,24,3);
        body.addView(u.text("电脑图库共 "+p.rows.size()+" 张",17,u.ink,true));u.gap(body,8);
        body.addView(u.body("生成时间  "+date(p.created)+"\n新增 "+p.added+" 张  ·  更新 "+p.changed+" 张\n预计新增占用 "+Item.size(p.needed)));
        if(p.removed>0){
            u.gap(body,10);
            body.addView(u.text("电脑已移除 "+p.removed+" 张。同步后将从手机图库移除对应副本，已过期的不能恢复。",14,u.red,true));
        }
        CheckBox reset=new CheckBox(a);
        if(p.full&&p.hidden>0){
            u.gap(body,8);reset.setText("重新接收在手机移除过的 "+p.hidden+" 张");
            reset.setTextColor(u.ink);reset.setTextSize(14);body.addView(reset);
        }
        u.gap(body,10);body.addView(u.body("手机单独添加的图片会保留。导入期间请保持应用打开。"));
        ScrollView scroll=new ScrollView(a);scroll.addView(body);
        new AlertDialog.Builder(a).setTitle(p.full?"导入完整图库":"应用增量更新").setView(scroll)
                .setPositiveButton(p.removed>0?"确认同步":"开始导入",(d,w)->install(p,reset.isChecked()))
                .setNegativeButton("取消",(d,w)->p.discard()).setOnCancelListener(d->p.discard()).show();
    }
    void install(Transfer.Plan plan,boolean reset){
        a.task("正在同步",true,progress->{
            Transfer.install(a.box.db,plan,reset,progress);a.box.cache.evictAll();return plan.rows.size();
        },n->{
            a.closeDetail();a.page=MainActivity.HOME;a.nav();a.showPage();a.refresh();
            a.say("同步完成，已核对 "+n+" 张表情");
            // A cumulative update in this folder may require the full snapshot just installed.
            if(plan.full&&plan.fromFolder&&!status.folder.isEmpty()&&a.active)check(true);
        },err->a.warn("同步未完成",Transfer.message(err)));
    }
}
