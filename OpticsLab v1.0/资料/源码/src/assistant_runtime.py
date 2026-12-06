"""One private loopback inference process per running OpticsLab assistant."""
import atexit
import json
import secrets
import socket
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from .assistant_bench import SCHEMA, object_schema
from .local_model import MODEL_FILE, installed, model_home


class LocalAssistant:
    def __init__(self):
        self.process = None
        self.closed = threading.Event()
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)
        self.http = build_opener(ProxyHandler({}))
        atexit.register(self.close)

    def close(self):
        self.closed.set()
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            self.process = None

    def start(self, progress):
        if not installed():
            raise ValueError("请先安装本地模型。")
        with self.lock:
            if self.closed.is_set():
                raise RuntimeError("助手已关闭。")
            if self.process is None or self.process.poll() is not None:
                folder = model_home()
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    self.port = sock.getsockname()[1]
                argv = [str(folder / "runtime" / "llama-server.exe"),
                        "-m", str(folder / MODEL_FILE), "--host", "127.0.0.1", "--port", str(self.port),
                        "--api-key", self.token, "--alias", "opticslab", "--offline", "--no-webui",
                        "--reasoning", "off", "--parallel", "1", "-c", "8192"]
                self.process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, cwd=folder,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            proc = self.process
        progress("正在连接本地模型…")
        deadline = time.monotonic() + 100
        while not self.closed.is_set() and time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"推理引擎启动失败（退出码 {proc.returncode}）。")
            try:
                self.request("/health", timeout=2)
                return
            except (TimeoutError, URLError, ConnectionError):
                self.closed.wait(.25)
        raise RuntimeError("模型启动超时，请重试。")

    def request(self, path, data=None, timeout=120):
        url = f"http://127.0.0.1:{self.port}{path}"
        req = Request(url, data=json.dumps(data, ensure_ascii=False).encode() if data is not None else None,
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        with self.http.open(req, timeout=timeout) as response:
            return json.load(response)

    def complete(self, messages, progress=lambda text: None):
        self.start(progress)
        progress("本地模型正在回答…")
        question = messages[-1]["content"].rsplit("\n学生：", 1)[-1]
        router = [
            {"role": "system", "content": "判断学生这一次的意图。answer=问原理、问读数、咨询方案或只回答；"
             "edit=在已有台面添加器件、调参数、移动位置；build=要求搭一套新实验或重新加载预设。"
             "例：把缝距改为0.45 mm → edit；能看到什么或请解释为什么 → answer；帮我搭双缝实验 → build。"},
            {"role": "user", "content": question},
        ]
        category = self.generate(router, object_schema({"intent": {"enum": ["answer", "edit", "build"]}}),
                                 max_tokens=32)["intent"]
        fields = dict(SCHEMA["properties"])
        if category != "build":
            fields["preset"] = {"const": ""}
        if category == "answer":
            fields.update(add={"const": []}, edits={"const": []})
        return self.generate(messages, object_schema(fields))

    def generate(self, messages, schema, max_tokens=900):
        body = {"model": "opticslab", "messages": messages, "temperature": 0,
                "max_tokens": max_tokens, "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "bench_reply", "schema": schema}}}
        try:
            answer = self.request("/v1/chat/completions", body)
        except HTTPError as exc:
            raise ValueError(f"本地推理请求失败（{exc.code}），可缩短问题或开始新对话后重试。") from exc
        choice = answer["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("回复超过长度，请将任务分成两步。")
        return json.loads(choice["message"]["content"])
