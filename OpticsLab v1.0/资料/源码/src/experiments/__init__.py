from ..model import Theme
from . import diffraction, guide_modes, resonance_lab, interference, interfaces, polarization, waves
from . import fdtd_lab, pulse_lab, wave_matter_lab
from . import interface_measure, nearfield_lab, film_workshop
from . import coherence_workshop, spectral_workshop, surface_workshop, heterodyne
from . import aperture_studio, propagation_studio, imaging_studio, holography
from . import vector_light, polar_measure, crystal_workshop, active_polar

THEMES = (
    Theme("wave", "光波与介质", "WAVES & MEDIA", "第 1–2 章",
          waves.EXPERIMENTS + wave_matter_lab.EXPERIMENTS + pulse_lab.EXPERIMENTS + fdtd_lab.EXPERIMENTS),
    Theme("interface", "界面与薄膜", "INTERFACES", "第 3 章",
          interfaces.EXPERIMENTS + interface_measure.EXPERIMENTS
          + nearfield_lab.EXPERIMENTS + film_workshop.EXPERIMENTS),
    Theme(
        "interference",
        "光的干涉",
        "INTERFERENCE",
        "第 4–5 章",
        interference.EXPERIMENTS + coherence_workshop.EXPERIMENTS
        + surface_workshop.EXPERIMENTS + spectral_workshop.EXPERIMENTS + heterodyne.EXPERIMENTS,
    ),
    Theme(
        "diffraction", "衍射与成像", "DIFFRACTION", "第 6–8 章", diffraction.EXPERIMENTS
        + aperture_studio.EXPERIMENTS + propagation_studio.EXPERIMENTS
        + imaging_studio.EXPERIMENTS + holography.EXPERIMENTS
    ),
    Theme(
        "polarization",
        "偏振与晶体",
        "POLARIZATION",
        "第 9–10 章",
        vector_light.EXPERIMENTS + polarization.EXPERIMENTS + polar_measure.EXPERIMENTS
        + crystal_workshop.EXPERIMENTS + active_polar.EXPERIMENTS,
    ),
    Theme("guide", "波导与谐振", "GUIDED OPTICS", "第 11–12 章",
          guide_modes.EXPERIMENTS + resonance_lab.EXPERIMENTS),
)
