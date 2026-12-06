"""Applied-optics calculations for the editable axis bench.

An extension calls ``register_backend(Backend(key, title, description, calculate))``
at startup. ``calculate(request: AnalysisRequest) -> AnalysisResult`` runs off the
GUI thread and must not mutate the bench or access widgets. The dialog lists every
registered backend. Metrics are (label, formatted value including unit) pairs.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .axis_model import Bench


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


@dataclass(frozen=True)
class ParaxialImage:
    """Ray (y in mm, θ in rad), reference plane just after the last thin lens."""

    object_z: float
    last_lens_z: float
    camera_z: float | None
    lens_count: int
    a: float
    b: float
    c: float
    d: float
    image_z: float | None
    magnification: float | None
    efl: float | None


class GeometryError(ValueError):
    """The selected path cannot supply an object-to-image conjugate."""


def paraxial_image(bench: Bench, camera_id: str | None = None) -> ParaxialImage:
    """Compute (-B/D, 1/D) after the last lens and EFL=-1/C in air.

    A specified camera terminates the optical train. By default the furthest
    downstream camera is used, or the end of the bench if there are no cameras.
    The last explicit upstream object defines the conjugate plane. Stops and
    polarization/diffraction elements have no first-order refracting power.
    """
    path = tuple(bench.ordered())
    cameras = [i for i, item in enumerate(path) if item.kind == "camera"]
    camera_z = None
    if camera_id is not None:
        cameras = [i for i in cameras if path[i].id == camera_id]
        if not cameras:
            raise GeometryError("所选相机不在光具座上。")
    if cameras:
        stop = cameras[-1]
        camera_z = path[stop].z_mm
        path = path[:stop]
    object_indices = [i for i, item in enumerate(path) if item.kind == "object"]
    if not object_indices:
        raise GeometryError("在待分析的透镜之前放置一个物体，可计算其共轭像面。")
    object_index = object_indices[-1]
    object_z = path[object_index].z_mm
    lenses = [item for item in path[object_index + 1:] if item.kind == "lens"]
    if not lenses:
        raise GeometryError("所选光路在物体之后没有透镜。")

    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    previous_z = object_z
    # Cancellation scales retain a finite, very weak single lens as powered.
    power_scale = angle_scale = 0.0
    for lens in lenses:
        distance = lens.z_mm - previous_z
        f = float(lens.params["f_mm"])
        if not math.isfinite(f) or f == 0:
            raise GeometryError("透镜焦距必须是非零有限值。")
        a, b = a + distance * c, b + distance * d  # free space
        power_scale = abs(c) + abs(a / f)
        angle_scale = abs(d) + abs(b / f)
        c, d = c - a / f, d - b / f  # thin lens
        previous_z = lens.z_mm
    at_infinity = abs(d) <= 1e-13 * angle_scale
    afocal = abs(c) <= 1e-13 * power_scale
    return ParaxialImage(
        object_z, previous_z, camera_z, len(lenses), a, b, c, d,
        None if at_infinity else previous_z - b / d,
        None if at_infinity else 1.0 / d,
        None if afocal else -1.0 / c,
    )


def focus_image(bench: Bench, camera_id: str | None = None) -> tuple[float, float] | None:
    """Return (absolute conjugate z in mm, signed lateral M), including virtual images."""
    try:
        image = paraxial_image(bench, camera_id)
    except GeometryError:
        return None
    if image.image_z is None or image.magnification is None:
        return None
    return image.image_z, image.magnification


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
    with tempfile.TemporaryDirectory(prefix="OpticsLabZOS-") as work:
        if request.lens_file is not None:
            selected = Path(request.lens_file)
            if selected.suffix.lower() != ".zmx" or not selected.is_file():
                return AnalysisResult("镜头文件不可用", "请选择已有的顺序模式 .zmx 文件。")
            # A private copy confines any OpticStudio-generated sidecars to this job.
            copy = Path(work) / "analysis.zmx"
            shutil.copyfile(selected, copy)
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


register_backend(Backend("abcd", "近轴成像 · ABCD", "计算当前光具座物体的共轭像面、放大率和有效焦距。", _abcd))
register_backend(Backend("zemax", "Zemax · ZOS-API",
                         "启动本机 OpticStudio 独立会话，检测 API 许可。也可选择自包含的顺序 .zmx 镜头，"
                         "读取其副本的一阶数据。该计算使用文件中的光学系统。", _zemax, "Zemax 顺序镜头 (*.zmx)"))
