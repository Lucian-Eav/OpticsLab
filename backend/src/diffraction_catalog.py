from .experiments import aperture_studio, propagation_studio, imaging_studio, holography

GROUPS = (("孔径与传播", ("fresnel", "aperturefield", "babinet", "zones", "talbot")),
          ("成像与滤波", ("pinhole", "airy", "imagequality", "abbe", "fourierbench")),
          ("分光与全息", ("grating", "gratingspec", "hologram")))
_labs = (aperture_studio, propagation_studio, imaging_studio, holography)
PRESETS = {k: items for lab in _labs for k, items in lab.PRESETS.items()}
SCAN_KEYS = {k: item for lab in _labs for k, item in lab.SCAN_KEYS.items()}
ENABLED = {k: rule for lab in _labs for k, rule in lab.ENABLED.items()}
VIEWS = {"pinhole": "camera", "babinet": "analysis", "zones": "analysis",
         "aperturefield": "analysis", "talbot": "analysis", "imagequality": "analysis",
         "fourierbench": "analysis", "gratingspec": "analysis", "hologram": "camera"}
