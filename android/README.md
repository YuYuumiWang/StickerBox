# 表情匣安卓版 1.1.0

Android 原生应用和 Windows 同步助手。包名 `cn.stickerbox.mobile`，版本号 10100，最低 API 28，编译及目标 API 36。已收到安装包的使用者可参阅 [手机使用说明](docs/使用说明.txt)。从源码运行的读者请先看下方的构建说明。

## 浏览和整理

[图库](docs/gallery-v11.png) · [随机推荐](docs/random.png) · [横屏推荐](docs/random-landscape.png) · [表情详情](docs/detail-v11.png)。截图中的图片均由测试代码生成。

* 从图库、收藏或最近使用页面点「随机」，即可从全部有效表情中等概率抽取至多 6 张。单批无重复，点「换一批」重新抽取。随机页可点开、切换、长按分享、编辑、移除和撤销。返回后保持原列表、筛选与滚动位置。
* `src/cn/stickerbox/mobile` 中的 MainActivity、Gallery、Picks、Detail、Sync 和 Ui 提供中文界面。手机按备注、标签、电脑已有的图中文字和格式筛选，多关键词取交集。手机没有运行电脑视觉模型或 OCR。

* Box 串行调度写入，另用两个解码线程和有上限的 LRU 缓存。Media 使用 [ImageDecoder](https://developer.android.com/reference/android/graphics/ImageDecoder) 解码大图。API 28 的动图单独使用软件绘制，规避实测的空白画面。不会转码供分享或另存的原始文件。
* OriginalProvider 通过 [Android 分享机制](https://developer.android.com/develop/ui/compose/sharing/send) 为单个原文件临时授权读取。应用未声明网络、全盘访问或读取相册的权限。手机 QQ 的目标包为 `com.tencent.mobileqq`。找不到可用入口时调起系统分享面板。收件人和最终发送由使用者选择。
* Catalog 保存手机元数据和各文件的归属。手机独立导入的图片在电脑清单移除后仍保留。每张图片从确认移除开始计时一小时，应用内检查和系统任务共同清理。系统限制任务执行时，重新启动会补清理。电脑回收站只发送编号和到期时间，手机不会重新下载已删除图片。

## 同步协议 v1

1. Windows 端 `desktop/pack.py` 以只读模式访问电脑版 SQLite，导出前后比对清单。媒体原始字节、缩略图及必要元数据进入包，不附带电脑路径、QQ 文件名、账号、视觉向量或运行环境。备注和图中文字可能含个人信息。
2. 完整包设定新的基准版本。增量包含当前全清单及基准后仍需传送的图片。漏掉中间版本时可以直接应用最新增量。已从清单移除过的图恢复时会携带原始内容。使用新完整包后，后续增量需以它为基准。手机拒绝较旧包和不同配对的图库。
3. ZIP 是文件容器。配对码在电脑上随机生成，由 PBKDF2-HMAC-SHA256 派生密钥，随机盐 16 字节，240000 次迭代。媒体按 512 KiB 分块，区分方向、批次、图片和序号进行 AES-GCM 认证加密。导入会验证内容摘要，使用数据库事务及可回收的暂存文件。完整包也可修复长度相同但内容已损坏的手机文件。
4. `Carry.java` 只导出手机独立加入且从未和电脑关联的新图片。每次手机导出含完整结束标记。`desktop/receive.py` 先核对整个包，再显示统计。使用者确认后，逐张复用电脑版的原图、预览和索引逻辑，只插入新记录。已有项、仍在回收站的项及确认期间已入库的重复项均跳过。停止接收保留已成功的记录。
5. 手机修改的已有图片备注、标签和星标优先在本地生效，未实现多端编辑合并。目录检查默认在打开应用时每七天触发一次，可改为每天或手动。只检查用户所选目录下的同步包和常见重名副本，超过 12 个候选时提示手选。没有后台网络服务。
6. 原图限制为每张 100 MiB、4000 万像素，预览上限为 4 MiB，一份传输清单最多 50000 条、24 MiB。具体可导入量受系统可用内存和存储空间影响。旧传输包是独立快照，清理回收站不会清除它们。

## 构建和更新

在 Windows 上准备 JDK 17、Android SDK Platform 36 和 Build Tools 36.0.0。设置 ANDROID_HOME、JAVA_HOME 后，在本目录运行以下 PowerShell 命令。应用只依赖 Android 系统 SDK。

```powershell
.\build.ps1
```

产物为 `out\StickerBox.apk`。脚本会用 [apksigner](https://developer.android.com/tools/apksigner) 和 zipalign 校验。更新 APK 时递增 AndroidManifest.xml 中的 versionCode 并同步版本显示。

* 首次构建会在当前 Windows 账户的 `%LOCALAPPDATA%\StickerBox\MobileSigning` 生成本地签名和受 DPAPI 保护的口令。密钥请另行妥善保管，覆盖更新需要相同的签名。可用 `-KeyHome` 为测试指定独立密钥目录。独立签名的 APK 无法直接覆盖不同签名的版本。

* 电脑配对资料保存在 `%LOCALAPPDATA%\StickerBox\PhoneLink\link.dat`。手机端通过 [Android Keystore](https://developer.android.com/privacy-and-security/keystore) 保护配对密钥。同步包加密与手机应用私有目录是两个不同的保护范围。手机图库需要离线解码，保存在应用私有存储内。
* 按[根目录的说明](../README.md)装好 Windows 依赖后，从仓库根目录运行 `.\.venv\Scripts\python.exe .\android\desktop\assistant_gui.py`。默认读取仓库根目录下的「图库」，把同步包写到仓库旁边的「表情匣手机版」文件夹。不同克隆在同一个 Windows 账户下会共用配对资料，测试请用下方的隔离入口。
* `build_helper.ps1` 用 Windows .NET Framework C# 编译器生成便携版助手启动器。它面向已有 `表情匣\runtime\pythonw.exe` 的便携目录，需将生成的 `手机同步助手.exe` 放在与「表情匣」同级的「表情匣手机版」中。使用源码时可以直接运行 Python 入口。

## 测试入口

在本目录运行下列命令。

```powershell
..\.venv\Scripts\python.exe -B -X utf8 .\tests\fixtures.py
..\.venv\Scripts\python.exe -B -X utf8 .\tests\transfer_checks.py
.\tests\build_tests.ps1
```

前两项生成临时合成图库，验证导出、恢复、取消、损坏文件、重复项、并发修改和反向接收。第三项构建独立签名的测试 APK，仅用于临时模拟器。可用 `-Python` 指定其他装好依赖的解释器。core 需要全新的测试数据，运行入口为 `cn.stickerbox.coretests/cn.stickerbox.mobile.CoreChecks`。receiver 是无网络的接收端，包名 `cn.stickerbox.probe`，用于核对分享文件的类型、长度和摘要。

1.1.0 使用 Android 9 模拟器测试了从 1.0.0 覆盖安装、随机抽取、同批切换、长按分享、移除与恢复、横屏以及筛选列表的滚动位置。核心检查覆盖小图库、回收站排除和 250 轮抽取。模拟器使用合成图片和离线测试接收端，实际手机及 QQ 兼容性以设备为准。

## 实现前对照

调研时检查了两款仍有近期发布记录且许可证明确的开源相册。代码为本项目独立实现。

* [Fossify Gallery](https://github.com/FossifyOrg/Gallery) 采用原生 Android 与 Kotlin 组件，项目以 [GPL-3.0](https://github.com/FossifyOrg/Gallery/blob/master/LICENSE) 发布，可查阅其[发布记录](https://github.com/FossifyOrg/Gallery/releases)。结合[大量图片下的响应问题](https://github.com/FossifyOrg/Gallery/issues/1092)，本项目把文件核对和缩略图解码放到后台，重点跑了大量图片导入及滚动。
* [Aves](https://github.com/deckerst/aves) 使用 Flutter，注重图库和元数据管理，以 [BSD-3-Clause](https://github.com/deckerst/aves/blob/develop/LICENSE) 发布，可查阅其[发布记录](https://github.com/deckerst/aves/releases)。参考[文件仍存在但无法访问的案例](https://github.com/deckerst/aves/issues/1009)，本项目导入后保存本机副本，只在检查传输包时需要外部文件夹授权。
