# 表情匣 · StickerBox

一个在本地整理和查找表情的工具。Windows 版可以导入图片文件夹或本机 QQ 个人表情缓存，用中文、截图或标签找图。Android 版可以独立使用，也可以隔一段时间从电脑接收更新。

![电脑版随机推荐，展示六张合成表情](docs/desktopPick.png)

<p>
  <img src="android/docs/gallery-v11.png" alt="安卓图库和筛选" width="30%">
  <img src="android/docs/random.png" alt="安卓随机推荐" width="30%">
  <img src="android/docs/detail-v11.png" alt="安卓表情详情" width="30%">
</p>

以上截图均使用测试程序生成的图片。[查看电脑版主窗口](docs/smallDesktop.png) · [查看手机横屏布局](android/docs/random-landscape.png)

## 常用操作

| 想做的事 | Windows | Android |
| --- | --- | --- |
| 随机挑几张 | 点「随机推荐」或按 `Ctrl + R` | 点图库、收藏或最近页面右上角的「随机」 |
| 查找 | 搜备注、标签、图中文字、文件名，或用 `Ctrl + V` 粘贴参考图 | 按关键词筛选，支持电脑已识别的图中文字 |
| 发给好友 | 复制、拖出或另存原图，动图保留原文件 | 长按分享，或在详情中点「发给 QQ」 |
| 整理 | 星标、备注、标签、找相似 | 星标、备注、标签、从系统分享菜单添加 |
| 恢复误删的图片 | 左侧「回收站」 | 「同步」→「回收站」 |

**Windows 滚轮浏览**会根据表情卡片的高度和系统滚轮行数调整距离。系统设为每格 3 行时，慢滚一格移动半排，连续快滚时每格最多移动一排。反向滚动会立即转向，按下鼠标会停止滑动，方便选中或拖出表情。停稳后，鼠标下的动图会继续预览。

**随机推荐**从全部有效表情中等概率抽取 6 张。图库不足 6 张时全部显示。每批内部不重复，换一批时独立抽取，允许再次遇到同一张图。星标、搜索、排序、使用次数均不影响概率。关闭推荐会回到原来的列表和浏览位置。

**连续删除**时，后面的图片依次补位。列表末尾不足一屏时会向上补齐。首次点击后，5 秒内再按一次确认才移入回收站。每张图可恢复 1 小时。到期后清理应用内副本和索引，关机或系统限制后台执行时会在下次运行补清理。删除不影响原来的 QQ 收藏或图片来源。

### Windows 动图补全

QQ 个人表情有时只有一张 PNG 预览，有时原始 GIF 使用了 `.jpg` 扩展名。表情匣按实际文件格式识别动图。把鼠标停在标有「动图」的卡片上可预览，详情页的「复制动图」保留原文件。

- 单张预览可点详情上方的「补全动图」。若已经从 QQ 另存了原文件，也可点「选择原件」，文件名可以不同。
- 批量处理可打开「从 QQ 导入」并点左下角的「补全动图」。该功能只在本机各 QQ 个人表情目录中按已有预览的编号查找，不扫描聊天图片目录或聊天数据库。
- 文件内容与预览编号匹配且能逐帧解码后，原记录就地更新，保留备注、标签、星标、使用次数与原排序时间。只有静态图、原件不可用、文件已重新编码或表情已移入回收站时，不会替换。

## 在 Windows 运行

以下命令在 Windows x64、Python 3.14、PowerShell 环境下测试。在仓库根目录执行。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 .\app.py
```

首次启动是空图库。按 `Ctrl + I` 导入图片，或将文件夹拖到网格中。图片保存在项目下的 `图库` 文件夹。中文版 Windows OCR 依赖系统可用的识别语言。默认可用文字检索和按颜色、轮廓找图。

### 可选的中文画面检索

运行下面的命令获取固定版本的 Chinese-CLIP 文件。脚本核对 SHA-256，在本地生成图像和文字两个编码器。完成后重启程序，等待索引建立，就能用「戴墨镜的猫」一类描述搜索。

```powershell
.\.venv\Scripts\python.exe .\tools\prepare_models.py
```

网络受限时，可以通过 `--source` 指定已下载的上游文件或另一台电脑上准备好的模型目录。具体步骤和文件摘要见[模型说明](models/README.md)。模型、Python 运行时和第三方二进制依赖均未放入仓库。

## Android 与手机同步

支持 Android 9 及以上。构建环境为 Windows、JDK 17、Android SDK Platform 36 和 Build Tools 36.0.0。设置 `JAVA_HOME` 和 `ANDROID_HOME` 后，从仓库根目录执行。

```powershell
.\android\build.ps1
```

安装生成的 `android\out\StickerBox.apk` 后，可以直接从手机选图。需要导入电脑图库时，先按上面步骤装好 Windows 依赖，再运行同步助手。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 .\android\desktop\assistant_gui.py
```

1. 在助手生成完整包，将 ZIP 传到手机，不要解压。首次导入时输入电脑上显示的 12 位配对码。
2. 以后传最新的增量包即可。手机可在打开应用时检查指定文件夹，频率可选每天、每周或手动。文件需自行传输。
3. 手机新加的表情可以单独导出带回电脑。两端对已有图片的备注、标签和星标不会自动合并。

详见[安卓版构建与协议说明](android/README.md)、[手机版使用说明](android/docs/使用说明.txt)和[电脑版使用说明](使用说明.txt)。便携版文档中的 EXE 为启动器，源码版使用上方命令启动。

## 测试

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -B -X utf8 .\android\tests\fixtures.py
.\.venv\Scripts\python.exe -B -X utf8 .\android\tests\transfer_checks.py
```

桌面回归测试使用临时图库和离屏 Qt 窗口，剪贴板测试使用模拟对象。测试覆盖透明 PNG、动图补全与播放、检索、推荐、连续滚轮输入、确认删除、滚动位置及回收站。视觉检索测试需要上面的可选模型。安卓核心测试和原图接收测试见[测试入口](android/README.md#测试入口)。

## 本地数据

- 这是独立的本地工具。电脑端仅读取选择的图片或缓存，发送消息前需在目标应用中自行确认。
- 图库、备注、同步包、配对码和签名材料属于本机数据。同步包为独立快照，之后在图库里删除的图片仍可能保存在旧包中。请妥善保管，不要上传到代码仓库。
- 本仓库仅提供项目源码、测试、图标、说明和合成示例截图。第三方模型的来源与许可见 [models](models/README.md)。
