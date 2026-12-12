from .experiments import coherence_workshop, spectral_workshop, surface_workshop, heterodyne

GROUPS = (("相干与光源", ("double", "youngpol", "virtual")),
          ("条纹与形貌", ("localization", "newton", "wedge", "whitescan")),
          ("精密干涉", ("michelson", "michelsonlab", "fp", "fplab", "heterodyne")))
_labs = (coherence_workshop, spectral_workshop, surface_workshop, heterodyne)
PRESETS = {key: presets for lab in _labs for key, presets in lab.PRESETS.items()}
SCAN_KEYS = {key: knob for lab in _labs for key, knob in lab.SCAN_KEYS.items()}
ENABLED = {key: rule for lab in _labs for key, rule in lab.ENABLED.items()}
VIEWS = {"youngpol": "camera", "virtual": "bench", "localization": "camera",
         "wedge": "analysis", "whitescan": "camera", "michelsonlab": "analysis",
         "fplab": "analysis", "heterodyne": "analysis"}
