"""Install the pinned Chinese-CLIP subgraphs without touching any library data."""
from argparse import ArgumentParser
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj, copyfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen

REV = "f26904860903e70e050b8f48255e5f48401816e9"
BASE = f"https://huggingface.co/Xenova/chinese-clip-vit-base-patch16/resolve/{REV}"
DEFAULT = Path(__file__).resolve().parents[1] / "models"
RAW = "onnx/model_quantized.onnx"
HASHES = {
    RAW: "a2c2849329eafb24100acec5a9421a39f8cb445296444c5c98855b69e5e7a751",
    "image.onnx": "c03aa8b1529057c0c2294a204eb898b40d33ba00b6d9c700c3800403ecf7c782",
    "text.onnx": "8ba0bc932efb6de0e012fe4a5b279b8b21799ac820f485706440884d6cc7dc19",
    "vocab.txt": "45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c",
}
PARTS = ("image.onnx", "text.onnx", "vocab.txt")


def verify(folder, name):
    path = folder / name
    if not path.is_file():
        raise SystemExit(f"缺少文件 {path}")
    with path.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != HASHES[name]:
            raise SystemExit(f"{path} 校验失败。请核对版本和文件完整性。")
    print(f"已校验 {name}", flush=True)


def prepare(source, destination):
    destination.mkdir(exist_ok=True, parents=True)
    missing = []
    for name in PARTS:
        path = destination / name
        if path.exists():
            verify(destination, name)
        else:
            missing.append(name)
    if not missing:
        return
    with TemporaryDirectory(dir=destination, prefix=".prepare-") as tmp:
        work = Path(tmp)
        if source is not None and all((source / f).is_file() for f in PARTS):
            for name in missing:
                copyfile(source / name, work / name)
        else:
            import onnx
            raw = source or work
            needed = (["vocab.txt"] if "vocab.txt" in missing else [])
            if any(name.endswith(".onnx") for name in missing):
                needed.append(RAW)
            for name in needed:
                if source is None:
                    print(f"正在获取 {name}", flush=True)
                    path = work / name
                    path.parent.mkdir(exist_ok=True)
                    with urlopen(f"{BASE}/{name}", timeout=60) as response, path.open("xb") as out:
                        copyfileobj(response, out, length=1024 * 1024)
                verify(raw, name)
            if "vocab.txt" in missing and source is not None:
                copyfile(raw / "vocab.txt", work / "vocab.txt")
            for kind, inputs in (("image", ["pixel_values"]), ("text", ["input_ids", "attention_mask"])):
                name = f"{kind}.onnx"
                if name in missing:
                    # Retain upstream shape metadata so the subgraphs match the published hashes.
                    onnx.utils.extract_model(str(raw / RAW), str(work / name), inputs,
                                             [f"{kind}_embeds"], infer_shapes=False)
        for name in missing:
            verify(work, name)
        for name in missing:
            (work / name).rename(destination / name)


if __name__ == "__main__":
    parser = ArgumentParser(description="为表情匣准备可选的本地画面检索模型")
    parser.add_argument("--source", type=Path, help="使用本地上游文件或已准备好的 models 文件夹")
    parser.add_argument("--output", type=Path, default=DEFAULT, help="默认为项目的 models 文件夹")
    args = parser.parse_args()
    try:
        prepare(args.source, args.output)
    except OSError as exc:
        raise SystemExit(f"模型准备失败。请检查网络和文件权限，也可使用 --source 指定本地目录。\n{exc}")
    print("画面模型已就绪，请重新启动表情匣。")
