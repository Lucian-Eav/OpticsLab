# OpticsLab · 光学实验室

![OpticsLab：紫色光场中的透镜、波前与干涉条纹](docs/brand/opticslab-banner.jpg)

在空白三维光学台上放置光源、透镜、光栅和相机，移动或旋转器件，就能在探测面上看到光斑、条纹与强度剖面。OpticsLab 是面向课后实验的 Python 桌面软件，可在 Windows 上离线运行。

**[下载 Windows 64 位版](https://github.com/Lucian-Eav/OpticsLab/releases/latest/download/OpticsLab-v1.0-Windows-x64.zip)** · [发行说明与校验文件](https://github.com/Lucian-Eav/OpticsLab/releases/latest) · [查看实验核验报告](OpticsLab%20v1.0/资料/自由搭建核验.md)

解压整个 ZIP，进入 `OpticsLab v1.0` 文件夹，双击 `OpticsLab v1.0.exe`。程序所需的 Python 和运行库都在同一目录下的 `_internal` 文件夹中。

窗口顶部分为 **物理光学** 和 **应用光学**。物理光学默认进入三维自由光学台，也可以选择二维同轴台或经典实验库。经典实验默认在上方展示三维场景，下方并排显示结果图和曲线；从右侧调参，可以直接比较现象与读数。应用光学提供二维几何光学台、**近轴成像 · ABCD** 和 **Zemax · ZOS-API** 接口。切换学科可保留当前实验。

想用中文搭光路，在物理光学顶部点击工作台选择框右侧的 **AI 助手 → 安装模型**。首次安装会下载 Qwen3-4B（约 2.5 GB）和推理引擎，建议预留 6 GB 空间。安装完成后即可离线对话，无需账号或 API 密钥。

试着输入「用 532 nm 的光搭一个双缝实验」，查看方案后点 **应用到三维台**。等相机给出读数，再输入「只把缝距改成 0.45 mm」，比较两次条纹间距。

![三维偏振实验：右侧调整两束光的振幅和相位，下方比较探针轨迹和场分量](OpticsLab%20v1.0/资料/界面预览/实机-观测与调参/07-三维偏振.png)

## 第一次搭光路

1. 打开 **示例光路 → 现象与测量 → 光栅双线分辨与滤光**。光源同时发出 450 nm 和 650 nm 两条谱线。
2. 选中透射光栅，在右侧改变栅距，观察相机中心峰两侧的一级衍射峰如何移动。
3. 选中相机，在顶部器件栏选择**光谱与偏振 → 带通滤光片**。将半高全宽设为 40 nm，把通带中心从 450 nm 切换到 650 nm，比较两次保留下来的峰。

## 实验范围

三维台提供 24 类可调元件和 37 条可编辑预设光路。二维同轴台的 8 个原有预设均已在三维台上重搭并定量验证。

经典实验库涵盖光波与介质、界面与薄膜、干涉、衍射与成像、偏振与晶体、波导与谐振六个主题。61 个专题中，10 个已在自由台上核验核心现象，26 个核验了部分观测量，25 个使用专用实验。通过 **示例光路 → 按专题查找搭建光路…** 可查看每个专题的测量方法与模型范围。

## 从源码运行

在 [源码目录](OpticsLab%20v1.0/资料/源码) 下使用 Python 3.10 或更高版本运行以下 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python OpticsLab.py
```

[源码与构建说明](OpticsLab%20v1.0/资料/源码/README.md) · [使用说明](OpticsLab%20v1.0/使用说明.txt) · [更多界面预览](OpticsLab%20v1.0/资料/界面预览)

OpticsLab is an offline physical optics lab for Windows. Build a free-space optical setup, change its components, and measure the resulting intensity at a detector.
