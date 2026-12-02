from ..model import Theme
from . import diffraction, guides, interference, interfaces, polarization, waves

THEMES = (
    Theme("wave", "光波与介质", "WAVES & MEDIA", "第 1–2 章", waves.EXPERIMENTS),
    Theme("interface", "界面与薄膜", "INTERFACES", "第 3 章", interfaces.EXPERIMENTS),
    Theme(
        "interference",
        "光的干涉",
        "INTERFERENCE",
        "第 4–5 章",
        interference.EXPERIMENTS,
    ),
    Theme(
        "diffraction", "衍射与成像", "DIFFRACTION", "第 6–8 章", diffraction.EXPERIMENTS
    ),
    Theme(
        "polarization",
        "偏振与晶体",
        "POLARIZATION",
        "第 9–10 章",
        polarization.EXPERIMENTS,
    ),
    Theme("guide", "波导与谐振", "GUIDED OPTICS", "第 11–12 章", guides.EXPERIMENTS),
)
