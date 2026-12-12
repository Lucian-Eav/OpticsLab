# OpticsLab 技术架构与科学计算说明

## 总体分层

OpticsLab 采用 **前端交互可视化层与 Python 科学计算内核解耦** 的本地桌面架构：

```text
Tauri 2 桌面壳 (src-tauri/)
 ├── 内嵌静态前端资源 (web/dist · React 19 + TypeScript + Three.js + KaTeX)
 └── 私有回环子进程 (127.0.0.1 随机端口 + 启动期随机 X-OpticsLab-Token)
      ├── 生产便携模式：sidecar/opticslab-backend.exe（PyInstaller 冻结独立运行）
      └── 开发调试模式：.venv Python 运行 src.backend.server
```

- **二进制 WebSocket 实时通道（`/ws/session`）**：99 项经典实验的参数滑条与自动扫描通过二进制帧流式回传 2D 场图、剖面曲线、相机 RGB 与 3D 光学台几何负载，保持 60–120 FPS 交互流畅度。
- **REST 计算接口（`/api/*`）**：承载三大自由光路工作台追迹/求解（`workbenches.py`）、五大定量分析模块（`analysis_studio.py`）与 AI 副驾驶工具路由及 SSE 流式对话（`copilot.py`）。
- **优雅退出保护**：窗口销毁或应用退出时由 Tauri Rust 侧自动终止子进程树，确保无残留后台进程。

## 科学计算原则

1. **真实求解优先**：所有实验、色散曲线、非线性拟合、光子学换算与近轴 ABCD 传播均由 Python `NumPy / SciPy` 物理核计算，前端仅负责呈现与交互，不以动画替代求解。
2. **统一真相源**：自由探索与引导实验共享同一套求解状态与读数；AI 副驾驶调用真实后端求解器执行材料查表、单位换算、矩阵计算与台面诊断，参数建议经边界钳位与步长对齐并须经用户确认才写入。
3. **数据复现保护**：三大自由台（`opticslab.space` / `opticslab.axis` / `opticslab.rays`）维持独立文档状态与脏标记；旧版 `observations.json` 保持严格只读恢复，绝不覆盖原始记录文件。

## 自动化验证

在 `backend/` 目录下运行全量单元测试：

```powershell
..\.venv\Scripts\python -m unittest discover -s tests -v
```

测试覆盖 99 项精选实验 + 5 项归档兼容专题的解析/数值基准、三大自由台追迹边界、分析中心 6 种拟合模型与 12 种材料文献值比对，以及 AI 副驾驶的离线/在线多轮工具调用与鉴权校验。
