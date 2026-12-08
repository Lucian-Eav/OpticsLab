"""Applied-optics calculators for independent prescriptions and lens files.

An extension calls ``register_backend(Backend(key, title, description, calculate))``
at startup. ``calculate(request: AnalysisRequest) -> AnalysisResult`` runs off the
GUI thread and must not mutate the bench or access widgets. The workspace lists every
registered backend. Metrics are (label, formatted value including unit) pairs.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .axis_model import Bench
from .axis_paraxial import GeometryError, ParaxialImage, focus_image, paraxial_image


@dataclass(frozen=True)
class AnalysisRequest:
    bench: Bench
    camera_id: str | None = None
    lens_file: Path | None = None


@dataclass(frozen=True)
class AnalysisResult:
    title: str
    detail: str
    metrics: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Backend:
    key: str
    title: str
    description: str
    calculate: Callable[[AnalysisRequest], AnalysisResult]
    file_filter: str = ""
    uses_bench: bool = True


_backends: dict[str, Backend] = {}


def register_backend(backend: Backend) -> None:
    """Register before opening the dialog; duplicate keys are rejected."""
    if not backend.key or not callable(backend.calculate):
        raise ValueError("计算后端需要有效标识和计算函数。")
    if backend.key in _backends:
        raise ValueError(f"计算后端已注册：{backend.key}")
    _backends[backend.key] = backend


def registered_backends() -> tuple[Backend, ...]:
    return tuple(_backends.values())


def _mm(x: float) -> str:
    return f"{x:.7g} mm"


def _abcd(request: AnalysisRequest) -> AnalysisResult:
    try:
        image = paraxial_image(request.bench, request.camera_id)
    except GeometryError as exc:
        return AnalysisResult("缺少成像条件", str(exc))
    rows = [
        ("参与成像的薄透镜", str(image.lens_count)),
        ("物平面 z", _mm(image.object_z)),
        ("末片透镜 z", _mm(image.last_lens_z)),
        ("系统有效焦距", "∞（无焦系统）" if image.efl is None else _mm(image.efl)),
    ]
    if image.image_z is None:
        title = "像在无穷远"
        rows.append(("共轭像面", "出射光束平行"))
    else:
        s = image.image_z - image.last_lens_z
        title = "实像" if s > 0 else "虚像" if s < 0 else "像在末片透镜平面"
        rows += [("共轭像面 z", _mm(image.image_z)), ("末片至像面的有符号距离", _mm(s)),
                 ("横向放大率", f"{image.magnification:+.7g} ×")]
    if image.camera_z is not None:
        rows.append(("相机 z", _mm(image.camera_z)))
        if image.image_z is not None and image.image_z >= image.last_lens_z:
            rows.append(("相机 z − 共轭像面 z", _mm(image.camera_z - image.image_z)))
    rows += [("A  /  D", f"{image.a:.7g}  /  {image.d:.7g}"),
             ("B  /  C", f"{_mm(image.b)}  /  {image.c:.7g} mm⁻¹")]
    return AnalysisResult(title, "矩阵从物平面算至末片透镜之后。采用空气中的近轴薄透镜模型，"
                          "忽略孔径截断、偏振、衍射与像差。", tuple(rows))


def _zemax(request: AnalysisRequest) -> AnalysisResult:
    if os.name != "nt":
        return AnalysisResult("无法连接", "本地 ZOS-API 接口需要 Windows 和 OpticStudio。")
    shell = Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    script = Path(__file__).resolve().parent / "assets" / "axis_zemax.ps1"
    command = [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    with ExitStack() as session:
        work = None
        if request.lens_file is not None:
            selected = Path(request.lens_file)
            if selected.suffix.lower() != ".zmx" or not selected.is_file():
                return AnalysisResult("镜头文件不可用", "请选择已有的顺序模式 .zmx 文件。")
            # A private copy confines any OpticStudio-generated sidecars to this job.
            try:
                work = session.enter_context(tempfile.TemporaryDirectory(prefix="OpticsLabZOS-"))
                copy = Path(work) / "analysis.zmx"
                shutil.copyfile(selected, copy)
            except OSError as exc:
                return AnalysisResult("无法创建镜头副本", f"请检查镜头文件的读取权限与临时目录的写入权限。\n{exc}")
            command.extend(["-LensFile", str(copy)])
        try:
            with subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as process:
                try:
                    output, _ = process.communicate(timeout=90)
                except subprocess.TimeoutExpired:
                    # This PowerShell process belongs to our standalone session.
                    # Restrict timeout cleanup to its descendants, never by image name.
                    if process.poll() is None:
                        killer = Path(os.environ["SystemRoot"], "System32", "taskkill.exe")
                        try:
                            subprocess.run([str(killer), "/T", "/F", "/PID", str(process.pid)],
                                           capture_output=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
                        finally:
                            if process.poll() is None:
                                process.kill()
                    return AnalysisResult("连接超时", "独立接口在 90 秒内未返回，请检查本机 OpticStudio 及许可证。")
        except OSError as exc:
            return AnalysisResult("无法启动接口", str(exc))
    try:
        data = json.loads(output.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        return AnalysisResult("接口未返回结果", f"PowerShell 退出代码 {process.returncode}。请检查安装与脚本执行策略。")
    installation = tuple((label, str(data[key])) for key, label in (
        ("version", "OpticStudio"), ("license", "API 许可状态"), ("install", "程序目录"))
                         if data.get(key))
    if data.get("status") == "unlicensed":
        return AnalysisResult("ZOS-API 未获授权", "已启动独立会话，IsValidLicenseForAPI 返回 False。", installation)
    if process.returncode or data.get("status") not in {"licensed", "calculated"}:
        return AnalysisResult("ZOS-API 无法完成操作", str(data.get("error", "未知错误")), installation)
    if data["status"] == "licensed":
        return AnalysisResult("ZOS-API 许可证可用", "独立会话已关闭，可以选择顺序镜头文件进行计算。", installation)
    rows = (("文件", Path(request.lens_file).name), ("有效焦距", f"{data['efl']:.7g} {data['units']}"),
            ("近轴横向放大率", f"{data['magnification']:+.7g} ×"),
            ("近轴工作 F 数", f"{data['fNumber']:.7g}"))
    return AnalysisResult("Zemax 顺序镜头的一阶结果", "GetFirstOrderData 读取所选文件副本的当前配置。", rows + installation)


register_backend(Backend("abcd", "近轴成像 · ABCD", "计算薄透镜组的共轭像面、横向放大率和有效焦距。", _abcd))
register_backend(Backend("zemax", "Zemax · ZOS-API",
                         "启动本机 OpticStudio 独立会话，检测 API 许可。也可选择自包含的顺序 .zmx 镜头，"
                         "读取其副本的一阶数据。", _zemax, "Zemax 顺序镜头 (*.zmx)", uses_bench=False))
