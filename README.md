<p align="center">
  <img src="docs/brand/opticslab-icon.png" alt="OpticsLab" width="84" />
</p>

<h1 align="center">OpticsLab · 物理光学交互式仿真实验室</h1>

<p align="center">
  <strong>99 项独立物理求解经典实验 · 三套自由光路工作台 · 五大定量分析中心 · 全站上下文光学 AI 副驾驶</strong><br />
  <sub>Tauri 2 + React + TypeScript + Three.js PBR + KaTeX + Python (NumPy / SciPy / FastAPI)</sub>
</p>

![OpticsLab：紫色光场中的透镜、波前与干涉条纹](docs/brand/opticslab-banner.jpg)

**[下载 Windows 64 位便携版 (OpticsLab-Windows-x64.zip)](https://github.com/Lucian-Eav/OpticsLab/releases/latest/download/OpticsLab-Windows-x64.zip)** · [发行说明与 SHA-256 校验](https://github.com/Lucian-Eav/OpticsLab/releases/latest) · [技术架构说明](docs/ARCHITECTURE.md)

> 完整解压 `OpticsLab-Windows-x64.zip` 后双击 `OpticsLab.exe` 即可离线运行（内置独立计算引擎，无需安装 Python，仅需 Windows 10/11 自带的 Edge WebView2 运行时）。

OpticsLab 是一款面向物理光学、应用光学与激光工程教学及科研探索的桌面仿真与定量分析软件。所有实验均基于真实的解析或数值物理计算内核实时求解，支持深色实验室与浅色科研报告双主题、高清实验出图与可打印报告导出，并可在 Windows 上构建零 Python 依赖的独立便携发行包。

---

## 核心特性

### 1. 八大光学领域 · 99 项精选交互式实验
覆盖物理光学与现代光学完整知识体系，每个领域下设二级子分类、悬停直觉参数提示、Three.js 实时三维光学台、二维场图与剖面曲线、KaTeX 公式讲解及自由探索 / 引导实验双模式：

| 光学领域 | 精选实验数 | 代表性专题 |
|---|---:|---|
| 几何光学 | 12 | 折射与全反射、薄/厚透镜成像、球差与色差、棱镜最小偏向角、光阑与视场 |
| 波动光学 | 17 | 杨氏双缝、迈克尔逊/马赫-曾德尔干涉、薄膜与劈尖、菲涅尔/夫琅禾费衍射、光栅、FDTD 电磁波 |
| 高斯光束与激光 | 12 | 高斯光束传播与聚焦、法布里-珀罗腔、谐振腔稳定性与衰荡、厄米/拉盖尔-高斯高阶模、脉冲与拍频 |
| 傅里叶光学 | 11 | 4f 空间滤波、阿贝二次成像、数字全息曝光与再现、自定义 96×96 孔径掩模绘制、光学相关器 |
| 偏振光学 | 12 | 马吕斯定律、布儒斯特角、波片与补偿器、斯托克斯参量测量、三维邦加球与穆勒矩阵、液晶像素与旋光 |
| 光与物质相互作用 | 12 | 瑞利/米氏散射、受迫电子与洛伦兹色散、偶极辐射、表面等离子体共振 (SPR)、界面电磁场探针 |
| 色散与光谱 | 11 | 正常/反常色散、群速度与脉冲展宽、棱镜与光栅光谱仪分辨本领、傅里叶变换光谱 |
| 光学仪器与系统 | 12 | 四步相移干涉 (PSI) 相位解包裹、阶跃光纤 LP 导模、望远镜/显微镜、夏克-哈特曼波前传感、OCT 层析 |

### 2. 三套独立自由光路工作台
- **三维自由光路工作台**：24 类可调光学器件、Three.js 工作室 PBR 玻璃/镜面质感与激光辉光开关、自由拖拽摆放与三维光线/相干光程追迹、四态相机诊断（命中 / 背面或遮挡 / 未命中 / 超出模型）与一键超采样 3D 高清图导出。
- **二维同轴光学台**：10 类器件沿光轴排布、波前衍射传播、共轭像面自动对焦与一键发送至 ABCD 分析。
- **二维几何追迹台**：透镜、反射镜、玻璃板与三棱镜二维光线追迹、全反射统计与屏面落点分析。

### 3. 五大模块光学定量分析中心（数据与分析）
支持从全部 99 项经典实验与自由台探测器一键 **「送入数据分析」**：
- **曲线非线性拟合与反演**：线性、高斯、洛伦兹、Voigt、指数衰减、余弦干涉条纹 6 种物理模型，输出 $\pm 1\sigma$ 标准误差、$R^2$、RMSE、残差子图、衍生物理量与 JSON/CSV 导出，支持粘贴/导入 CSV 数据。
- **A/B 曲线叠加对比**：同时对比 2～4 条实验曲线，自动插值绘制 $y_A - y_B$ 差值图并量化峰值位移、RMS 差异与 Pearson 相关系数。
- **光学材料色散数据库**：内置 12 种真实材料（Schott N-BK7 / N-SF11 / N-F2 / N-LAK9、熔融石英、CaF₂、蓝宝石、冰洲石 o/e、纯水、单晶硅 IR、金属金 Drude-Lorentz），实时绘制 $n(\lambda)$、$n_g(\lambda)$、GVD、金属反射率 $R$ 与消光系数 $\kappa$，自动计算 **消色差双胶合配对** 并一键推送至 ABCD 厚透镜级联或二维同轴台。
- **光子学换算器**：光谱与量子换算、高斯光束与激光链路、透过率/OD/dB 与 mW/dBm 实时换算。
- **通用可编辑 ABCD 级联矩阵 + ZOS-API**：6 类近轴元件自由组合、$2\times 2$ 矩阵与焦距/主面/稳腔判据、近轴光线与高斯光束包络图，并保留二维同轴台副本分析与本机 Zemax ZOS-API 接口。

### 4. 全站上下文感知光学 AI 副驾驶
- **多引擎自由切换**：原生支持 OpenAI 兼容协议（内置 DeepSeek / OpenAI / Google Gemini 兼容 / 本机 Ollama / 自定义服务预设）、本地 GGUF 模型以及**零配置离线光学引擎**（API 密钥仅存本机用户配置目录，绝不入库或明文回传）。
- **真实物理工具调用**：内置 7 项后端求解工具（实验检索、原理指南、带边界钳位校验的一键调参建议、材料色散查询、光子学换算、ABCD 级联矩阵、三维台面诊断与同轴对齐），支持 SSE 流式输出、Markdown + KaTeX 公式渲染与可交互操作卡片。

### 5. 学习路线、双主题与实验报告
- **学习与实验指南**：4 条进阶学习路径、99 项实验完成打卡与领域/现象筛选。
- **深浅双主题与出图**：一键切换「深色实验室」与「浅色科研报告」双主题；支持一键导出高清实验图（`.png`）、Markdown 实验报告（`.md`）与内嵌 MathML 公式的可打印白底报告（`.html`）。
- **项目管理与兼容恢复**：支持自由台 `.json` 文档统一读写、新版实验笔记本地持久化，以及旧版 `observations.json` 严格只读恢复。

---

## 目录结构

```text
OpticsLab/
├── backend/                  # Python 科学计算内核、FastAPI/WebSocket 服务与自动化测试
│   ├── src/
│   │   ├── experiments/      # 99 项精选实验 + 5 项归档兼容物理求解内核
│   │   ├── backend/          # FastAPI 服务、二进制帧协议、分析引擎与 AI 副驾驶后端
│   │   ├── lesson_notes/     # 公式、读数与实验讲解数据
│   │   └── assets/           # 品牌标识与八大领域光学线稿资源
│   └── tests/                # 独立物理基准、分析中心与 AI 副驾驶单元测试
├── packages/
│   └── physicslab-ui/        # 共享科学工作台 UI 组件库与视觉令牌
├── web/                      # React 19 + TypeScript + Three.js + KaTeX 桌面前端
├── src-tauri/                # Tauri 2 Rust 桌面壳（支持独立 Sidecar 与开发态自动回退）
├── scripts/
│   └── build_portable_release.ps1  # Windows x64 零依赖便携发行包一键构建脚本
└── docs/
    ├── ARCHITECTURE.md       # 系统架构与科学计算边界说明
    └── brand/                # 项目图标与横幅
```

---

## 快速开始（从源码开发与运行）

### 环境要求
- **Python 3.10+**
- **Node.js 20+**
- **Rust 工具链**（仅在编译 Tauri 桌面原生壳时需要）
- Windows 10 / 11（需已安装 Microsoft Edge WebView2 运行时）

### 1. 配置 Python 后端环境

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

运行后端核心自动化测试：

```powershell
cd backend
..\.venv\Scripts\python -m unittest tests/test_analysis_studio.py tests/test_copilot.py -v
```

### 2. 构建前端与 Tauri 桌面应用

```powershell
cd web
npm install
npm run typecheck
npx vite build

cd ..\src-tauri
cargo build --release --features custom-protocol
```

构建完成后直接运行 `src-tauri\target\release\opticslab.exe`（自动使用仓库 `.venv` 启动本地后端）。

### 3. 一键打包零 Python 依赖的 Windows 便携发行版

```powershell
.\.venv\Scripts\pip install pyinstaller
.\scripts\build_portable_release.ps1
```

产出目录位于 `dist-release\OpticsLab-win64\`，包含主程序 `OpticsLab.exe` 与内置 `sidecar\opticslab-backend.exe`，可整体复制到任意 Windows 64 位电脑离线运行。

---

## English Summary

**OpticsLab** is an interactive desktop physical optics simulation and quantitative analysis laboratory for Windows, built with **Tauri 2, React, TypeScript, Three.js, KaTeX, and Python (NumPy / SciPy / FastAPI)**. It ships with **99 curated physics-backed optical experiments** across 8 domains, **3 free-form optical workbenches** (3D Free-Space PBR, 2D Coaxial Wave Bench, 2D Geometric Ray Bench), a **5-module Optical Analysis Studio** (nonlinear curve fitting, A/B comparison, 12-material Sellmeier/Drude-Lorentz dispersion database, photonics calculator, and editable ABCD cascade + ZOS-API), Light/Dark themes, printable lab report export, and a **context-aware Optical AI Copilot** with server-side real physics tool calling.
