"""Local transfer companion. Exports and review are read-only. New entries require confirmation."""
from __future__ import annotations
import ctypes
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent.parent/"vendor"))
from PySide6.QtCore import Qt,Signal,QThread,QTimer,QUrl
from PySide6.QtGui import QDesktopServices,QFont,QIcon,QPixmap
from PySide6.QtWidgets import (QApplication,QFrame,QHBoxLayout,QVBoxLayout,QLabel,
                                 QProgressBar,QPushButton,QWidget,QMessageBox,QFileDialog)
import pack
import receive

STYLE="""
QWidget{color:#23233b;background:#f6f7fb;font-family:'Microsoft YaHei UI';font-size:14px;}
QFrame#paper{background:white;border-radius:17px;border:1px solid #e8e8f1;}
QLabel{background:transparent;border:0;}
QLabel[role=title]{font-size:23px;font-weight:700;}
QLabel[role=head]{font-size:16px;font-weight:700;}
QLabel[role=sub]{font-size:13px;color:#686a86;}
QLabel[role=code]{font-family:Consolas,monospace;font-size:25px;font-weight:700;color:#5844cf;}
QLabel[role=ok]{font-size:13px;color:#347660;}
QLabel[role=error]{font-size:13px;color:#b73c54;}
QPushButton{font-weight:600;border:0;background:#efedff;color:#5945d4;border-radius:10px;padding:10px 16px;min-height:20px;}
QPushButton:hover{background:#e4dfff;}
QPushButton:pressed{background:#d8d1ff;}
QPushButton[role=primary]{background:#6350e1;color:white;}
QPushButton[role=primary]:hover{background:#5140c9;}
QPushButton[role=primary]:pressed{background:#4835bc;}
QPushButton[role=link]{background:transparent;color:#5945d4;padding:6px 10px;}
QPushButton[role=link]:hover{background:#eeebff;}
QPushButton:disabled{background:#edeef5;color:#9295ad;}
QProgressBar{background:#ebeaf6;border:none;border-radius:4px;height:8px;}
QProgressBar::chunk{background:#6b5ce7;border-radius:4px;}
"""
def label(text,role="",wrap=False):
    w=QLabel(text);w.setTextFormat(Qt.TextFormat.PlainText)
    if role:w.setProperty("role",role)
    if wrap:w.setWordWrap(True)
    return w
def button(text,invoke,role=""):
    b=QPushButton(text)
    if role:b.setProperty("role",role)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(invoke)
    return b
def paper(parent):
    frame=QFrame();frame.setObjectName("paper")
    content=QVBoxLayout(frame);content.setContentsMargins(19,16,19,16);content.setSpacing(9)
    parent.addWidget(frame)
    return content

class Job(QThread):
    changed=Signal(int,int)
    def __init__(self,full,home,output,root,kind="export",source=None):
        super().__init__()
        self.cancel=threading.Event()
        self.full,self.home,self.output,self.root=full,home,output,root
        self.kind,self.source=kind,source
        self.result=None
        self.error=None
    def run(self):
        try:
            args=dict(root=self.root,home=self.home,progress=self.changed.emit,cancelled=self.cancel.is_set)
            if self.kind=="review":self.result=receive.review(self.source,**args)
            elif self.kind=="receive":self.result=receive.apply(self.source,**args)
            else:self.result=pack.export(self.full,output=self.output,**args)
        except pack.ExportError as e:self.error=str(e)
        except PermissionError:self.error="无法写入文件，请关闭正在占用同步包的窗口并检查文件夹权限。"
        except OSError as e:self.error="磁盘空间不足，请腾出空间后重试。" if e.errno==28 else "文件暂时不可读取，请确认图库完整后重试。"
        except Exception:self.error="操作未完成。请检查文件是否完整及当前 Windows 账户后重试。"

class Window(QWidget):
    def __init__(self,home=pack.HOME,output=pack.OUTPUT,root=None):
        super().__init__()
        self.home,self.output,self.root=home,output,root
        self.job=None
        self.setWindowTitle("表情匣  ·  手机同步助手")
        self.setWindowIcon(QIcon(str(pack.APP/"ui"/"app.ico")))
        self.setMinimumWidth(520)
        self.resize(578,570)
        self.setStyleSheet(STYLE)
        layout=QVBoxLayout(self);layout.setContentsMargins(23,18,23,16);layout.setSpacing(11)
        header=QHBoxLayout();header.setSpacing(13)
        logo=QLabel();logo.setPixmap(QIcon(str(pack.APP/"ui"/"logo.svg")).pixmap(52,52))
        header.addWidget(logo)
        text=QVBoxLayout();text.setSpacing(3)
        text.addWidget(label("手机同步助手","title"))
        text.addWidget(label("本地加密传输  ·  无需登录或联网","sub"))
        header.addLayout(text);header.addStretch()
        self.open=button("打开文件夹",self.folder,"link");header.addWidget(self.open)
        layout.addLayout(header)
        pairing=paper(layout)
        pairing.addWidget(label("首次配对","head"))
        pairing.addWidget(label("手机打开表情匣，选择完整图库 ZIP，再输入下方 12 位配对码。","sub",True))
        codes=QHBoxLayout()
        self.code=label("••••  ••••  ••••","code");codes.addWidget(self.code)
        codes.addStretch()
        self.reveal=button("查看配对码",self.toggle);codes.addWidget(self.reveal)
        pairing.addLayout(codes)
        self.cover=QTimer(self);self.cover.setSingleShot(True);self.cover.timeout.connect(self.hide_code)
        self.shown=False
        files=paper(layout)
        files.addWidget(label("准备手机图库","head"))
        self.recent=label("","sub",True);files.addWidget(self.recent)
        actions=QHBoxLayout();actions.setSpacing(10)
        self.full=button("生成完整图库",lambda:self.build(True))
        self.update=button("生成增量更新",lambda:self.build(False),"primary")
        actions.addWidget(self.full);actions.addWidget(self.update)
        files.addLayout(actions)
        files.addWidget(label("第一次用完整包。以后只传最新的增量包，包含上次完整包之后的新增图片和当前备注、星标及删除状态。","sub",True))
        self.progress=QProgressBar();self.progress.setFixedHeight(8);self.progress.setTextVisible(False);self.progress.hide()
        files.addWidget(self.progress)
        feedback=QHBoxLayout()
        self.result=label("","sub",True);feedback.addWidget(self.result,1)
        self.stop=button("取消",self.abort,"link");self.stop.hide();feedback.addWidget(self.stop)
        files.addLayout(feedback)
        back=paper(layout)
        line=QHBoxLayout()
        line.addWidget(label("把手机新图添加到电脑","head"),1)
        self.receive=button("接收手机新增",self.choose_return)
        line.addWidget(self.receive)
        back.addLayout(line)
        layout.addStretch(1)
        foot=label("用数据线把 APK 和 ZIP 复制到手机。APK 只需安装一次，ZIP 无需解压。请单独保管配对码。手机新图可从同步页导出，接收时先核对再添加。","sub",True)
        layout.addWidget(foot)
        self.refresh()
        self.setMinimumHeight(max(530,self.sizeHint().height()))
        self.resize(578,max(550,self.sizeHint().height()))
    def refresh(self):
        st=pack.status(self.home)
        has_full=bool(st.get("base"))
        self.update.setEnabled(has_full)
        self.receive.setEnabled(has_full)
        if has_full:
            stamp=datetime.fromtimestamp(st["date"]/1000).strftime("%Y-%m-%d  %H:%M")
            kind="完整包" if st["full"] else "增量包"
            self.recent.setText(f"上次生成  {stamp} · {kind} · 图库共 {st['count']:,} 张")
        else:
            self.recent.setText("还没有生成过同步包，请先准备完整图库。")
        if not self.result.text():
            self.say("文件会保存到“表情匣手机版”文件夹。","sub")
    def folder(self):
        self.output.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output)))
    def toggle(self):
        if self.shown:return self.hide_code()
        if self.job:return
        try:st=pack.status(self.home)
        except (OSError,pack.ExportError):
            self.say("配对资料暂时不可用，请等另一个窗口处理完毕再试。","error");return
        self.code.setText("  ".join(st["code"][k:k+4] for k in range(0,12,4)))
        self.shown=True;self.reveal.setText("隐藏配对码");self.cover.start(60000)
    def hide_code(self):
        self.code.setText("••••  ••••  ••••");self.reveal.setText("查看配对码");self.shown=False;self.cover.stop()
    def say(self,text,role):
        self.result.setProperty("role",role);self.result.style().unpolish(self.result);self.result.style().polish(self.result)
        self.result.setText(text)
    def build(self,full):
        if self.job:return
        target=self.output/(pack.FULL if full else pack.UPDATE)
        if target.exists():
            title="重新生成完整图库？" if full else "更新增量包？"
            msg=("会替换此工具上次生成的完整包。接下来请先把新完整包导入手机，让后续增量更新能接上。"
                 if full else "会替换此工具上次生成的增量包。完整包和电脑版图库保持不变。")
            box=QMessageBox(QMessageBox.Icon.Question,title,msg,parent=self)
            yes=box.addButton("继续生成",QMessageBox.ButtonRole.AcceptRole)
            box.addButton("取消",QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton()!=yes:return
        self.start_job(Job(full,self.home,self.output,self.root))
    def choose_return(self):
        if self.job:return
        self.hide_code()
        file,_=QFileDialog.getOpenFileName(self,"选择手机导出的新增包",str(self.output),"手机新增包 (*.zip)")
        if file:self.start_job(Job(False,self.home,self.output,self.root,"review",Path(file)))
    def reviewed(self,plan):
        count=len(plan.wanted)
        if not count:
            self.say(f"无新图，已跳过 {plan.duplicate} 张重复图片和回收站内的 {plan.trashed} 张。","ok")
            return
        size=f"{plan.size/1048576:.1f} MB" if plan.size>=1048576 else f"{max(1,round(plan.size/1024)):,} KB"
        msg=(f"手机包共 {plan.total:,} 张。可添加 {count:,} 张新图（{size}），跳过 {plan.duplicate:,} 张重复图片和回收站内的 {plan.trashed:,} 张。\n\n"
             "新图会带上手机的备注、标签和星标。电脑现有图片保持不变。中途停止会保留已添加的图片。")
        box=QMessageBox(QMessageBox.Icon.Question,"添加手机新图到电脑图库？",msg,parent=self)
        yes=box.addButton(f"添加 {count:,} 张",QMessageBox.ButtonRole.AcceptRole)
        no=box.addButton("取消",QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        self.say("核对完成，等待确认。","sub")
        box.exec()
        if box.clickedButton()!=yes:
            self.say("已取消，电脑图库保持不变。","sub");return
        self.start_job(Job(False,self.home,self.output,self.root,"receive",plan))
    def start_job(self,job):
        self.hide_code();self.progress.setRange(0,0);self.progress.show()
        for b in [self.reveal,self.full,self.update,self.receive]:b.setEnabled(False)
        self.stop.setEnabled(True);self.stop.show()
        self.say({"review":"正在核对手机新增包…","receive":"复核文件并添加手机新图…","export":"正在检查原图和预览…"}[job.kind],"sub")
        self.job=job
        self.job.changed.connect(self.step);self.job.finished.connect(self.finish)
        self.job.start()
    def step(self,n,total):
        if not self.job:return
        self.progress.setRange(0,max(1,total));self.progress.setValue(n)
        label={"review":"核对手机新增包","receive":"正在添加新图","export":"加密打包中"}[self.job.kind]
        self.say(f"{label}   {n:,} / {total:,}" if total else "正在写入更新清单…","sub")
    def abort(self):
        if self.job:self.job.cancel.set();self.stop.setEnabled(False)
    def finish(self):
        job=self.job;self.job=None
        self.stop.hide();self.progress.hide()
        self.reveal.setEnabled(True);self.full.setEnabled(True)
        try:self.refresh()
        except (OSError,pack.ExportError):
            self.update.setEnabled(True);self.receive.setEnabled(True)
        if job.error:self.say(job.error,"error")
        elif job.kind=="review":self.reviewed(job.result)
        elif job.kind=="receive":
            r=job.result
            message=("已停止，" if r["cancelled"] else "")+f"添加 {r['added']:,} 张"
            if r["skipped"]:message+=f"，跳过 {r['skipped']:,} 张"
            if r["failed"]:message+=f"，失败 {r['failed']:,} 张，请检查图片和磁盘空间"
            if r["added"]:message+="。重新打开电脑版查看，再生成增量包给手机"
            self.say(message+"。","error" if r["failed"] else "ok")
        else:
            result=job.result
            size=result["size"]
            amount=f"{size/1048576:.1f} MB" if size>=1048576 else f"{max(1,round(size/1024)):,} KB"
            contents=f"含 {result['changed']:,} 张图片" if result["changed"] else "仅更新清单"
            self.say(f"已生成 {result['path'].name}   ·   {amount}，{contents}。","ok")
        job.deleteLater()
    def closeEvent(self,e):
        self.hide_code()
        if self.job is not None:
            self.abort();self.say("正在取消，请稍后再关闭窗口。","sub");e.ignore()
        else:e.accept()

if __name__=="__main__":
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    try:
        w=Window();w.show();sys.exit(app.exec())
    except Exception as e:
        message=str(e) if isinstance(e,pack.ExportError) else "请确认文件夹完整，或稍候再打开同步助手。"
        QMessageBox.critical(None,"表情匣",message)
        sys.exit(1)
