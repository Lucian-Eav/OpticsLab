"""Install the optional Windows inference runtime in the current user's profile."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile


MODEL_FILE = "Qwen3-4B-Q4_K_M.gguf"
MODEL_URL = ("https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/"
             "bc640142c66e1fdd12af0bd68f40445458f3869b/" + MODEL_FILE)
MODELSCOPE_URL = "https://www.modelscope.cn/models/Qwen/Qwen3-4B-GGUF/resolve/master/" + MODEL_FILE
MODEL_SIZE = 2497280256
MODEL_HASH = "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
BUILD = "b13026"
RUNTIME_URL = (f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/"
               f"llama-{BUILD}-bin-win-vulkan-x64.zip")
RUNTIME_HASH = "71bd2f346378356ce0bc47fad524d366e6a1e24b6d1d3271f88e5a58ea4143b0"


def model_home():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "OpticsLab" / "models" / BUILD


def installed():
    folder = model_home()
    return ((folder / "runtime" / "llama-server.exe").is_file()
            and (folder / MODEL_FILE).is_file() and (folder / MODEL_FILE).stat().st_size == MODEL_SIZE)


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(4 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} 校验失败，请重试下载。")


def install(progress=print):
    folder = model_home()
    folder.mkdir(parents=True, exist_ok=True)
    if installed():
        return
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        exe = folder / "runtime" / "llama-server.exe"
        if not exe.exists():
            progress("正在下载 Windows 推理引擎…")
            archive = work / "runtime.zip"
            with urlopen(RUNTIME_URL, timeout=120) as response, archive.open("wb") as out:
                shutil.copyfileobj(response, out)
            verify(archive, RUNTIME_HASH)
            extracted = work / "runtime"
            with ZipFile(archive) as zipped:
                zipped.extractall(extracted)
            binary = next(extracted.rglob("llama-server.exe"))
            if not exe.exists():
                binary.parent.replace(exe.parent)
        if installed():
            return
        chunk_size = 32 << 20
        spans = [(i, min(i + chunk_size, MODEL_SIZE)-1) for i in range(0, MODEL_SIZE, chunk_size)]
        # Fixed, content-addressed parts allow interrupted downloads to resume.
        parts = folder / ("parts-" + MODEL_HASH[:12])
        parts.mkdir(exist_ok=True)

        def fetch(span):
            start, end = span
            path = parts / str(start)
            if path.exists() and path.stat().st_size == end - start + 1:
                return path
            for attempt in range(4):
                try:
                    prefer_cn = os.environ.get("OPTICSLAB_MODEL_SOURCE") == "modelscope"
                    source = MODELSCOPE_URL if prefer_cn != (attempt >= 2) else MODEL_URL
                    url = f"{source}?download=true&part={start}&t={time.time_ns()}"
                    req = Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "OpticsLab"})
                    pending = work / str(start)
                    with urlopen(req, timeout=90) as response, pending.open("wb") as out:
                        if response.headers.get("Content-Range") != f"bytes {start}-{end}/{MODEL_SIZE}":
                            raise ValueError("模型服务器返回的分段范围不符。")
                        shutil.copyfileobj(response, out, 1 << 20)
                    if pending.stat().st_size != end - start + 1:
                        raise OSError("下载中断。")
                    pending.replace(path)
                    return path
                except (OSError, ValueError):
                    if attempt == 3:
                        raise
                    time.sleep(1 + attempt)

        progress("正在下载 Qwen3-4B 模型（2.50 GB）…")
        with ThreadPoolExecutor(max_workers=8) as pool, (work / MODEL_FILE).open("wb") as out:
            for i, part in enumerate(pool.map(fetch, spans), 1):
                with part.open("rb") as stream:
                    shutil.copyfileobj(stream, out, 1 << 20)
                progress(f"模型下载与合并 {i * 100 // len(spans)}%")
        try:
            verify(work / MODEL_FILE, MODEL_HASH)
        except ValueError:
            for start, _ in spans:
                (parts / str(start)).unlink(missing_ok=True)
            raise
        (work / MODEL_FILE).replace(folder / MODEL_FILE)
        for start, _ in spans:
            (parts / str(start)).unlink(missing_ok=True)
    progress("本地模型已就绪")


if __name__ == "__main__":
    install()
