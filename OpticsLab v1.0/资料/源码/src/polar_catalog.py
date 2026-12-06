from .experiments import active_polar, crystal_workshop, polar_measure, vector_light


GROUPS = (("偏振态与测量", ("vectorlight", "polarimeter", "waveplate", "compensator")),
          ("晶体与分束", ("calcite", "crystal", "prisms")),
          ("旋光与液晶", ("rotation", "lcdpixel")))
LABS = (vector_light, polar_measure, crystal_workshop, active_polar)
PRESETS = {key: val for lab in LABS for key,val in lab.PRESETS.items()}
SCAN_KEYS = {key: val for lab in LABS for key,val in lab.SCAN_KEYS.items()}
ENABLED = {key: val for lab in LABS for key,val in lab.ENABLED.items()}
ACTION_LABS = {key: lab for lab in (active_polar, polar_measure) for key in lab.ACTIONS}
VIEWS = {"vectorlight":"scope", "polarimeter":"analysis", "compensator":"analysis",
         "calcite":"camera", "prisms":"bench", "rotation":"analysis", "lcdpixel":"analysis"}

# Wavelengths for fixed-line sources without a wavelength control.
FIXED_NM = {"calcite":589.3, "prisms":589.3, "rotation":589.3, "polarimeter":532.}
