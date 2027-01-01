# 本地中文检索模型

程序通过 ONNX Runtime 在本机计算向量，无需 API 密钥，运行时不联网。图像和中文短句分别使用独立的编码器，结果为 512 维单位向量，按余弦相似度排列。相似度仅代表排序依据。对细小元素、相似动作、反讽和图中文字的理解有限。

## 来源

- [Chinese-CLIP 项目](https://github.com/OFA-Sys/Chinese-CLIP) 的 MIT 许可保留于同目录 MIT-LICENSE.txt。
- [OFA-Sys 原始模型](https://huggingface.co/OFA-Sys/chinese-clip-vit-base-patch16)
- [Xenova 的量化 ONNX 文件、预处理配置及词表](https://huggingface.co/Xenova/chinese-clip-vit-base-patch16/tree/f26904860903e70e050b8f48255e5f48401816e9)

## 本地文件

源码版默认启用文字检索、按颜色和轮廓找图、随机推荐、收藏与回收站。要按中文描述匹配画面，请在项目根目录安装依赖并从以下方式选一种准备模型。准备完成后重启表情匣，已有图库会继续补全索引。

```powershell
# 下载固定版本的上游文件，校验后提取
.\.venv\Scripts\python.exe .\tools\prepare_models.py

# 或者指定本地目录，其中有 vocab.txt 和 onnx\model_quantized.onnx
.\.venv\Scripts\python.exe .\tools\prepare_models.py --source D:\ChineseCLIP

# 也可以使用已经准备好的模型目录，内含下表中的 image.onnx、text.onnx 和 vocab.txt
.\.venv\Scripts\python.exe .\tools\prepare_models.py --source D:\StickerBoxModels
```

脚本只处理以上固定文件，使用 SHA-256 校验已有文件和新生成的文件。若存在同名但校验失败的文件，脚本会停止并保留原文件。手动获取时请使用上方链接中的固定版本，并保留相对目录结构。

从上游 onnx/model_quantized.onnx 使用 onnx 1.24.0 的 utils.extract_model 提取图像与文字两个子图，设置 `infer_shapes=False` 保留现有形状信息。图像按上游设置缩放为 224 × 224 像素。文本使用上游 vocab.txt 做 WordPiece 分词，最多保留前 62 个词元和两个特殊标记。

| 文件 | SHA-256 |
| --- | --- |
| 上游 onnx/model_quantized.onnx | a2c2849329eafb24100acec5a9421a39f8cb445296444c5c98855b69e5e7a751 |
| image.onnx | c03aa8b1529057c0c2294a204eb898b40d33ba00b6d9c700c3800403ecf7c782 |
| text.onnx | 8ba0bc932efb6de0e012fe4a5b279b8b21799ac820f485706440884d6cc7dc19 |
| vocab.txt | 45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c |
