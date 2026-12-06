"""Controls shared by the interface measurement benches and the layer workshop."""

from .experiments import interface_measure, nearfield_lab, film_workshop

INTERFACE_GROUPS = (
    ("界面测量", ("interface", "window", "boundary")),
    ("全反射与近场", ("tirpolar", "ftir", "ghshift")),
    ("薄膜设计", ("film", "plate", "filmcolor", "bragg")),
)

_labs = (interface_measure, nearfield_lab, film_workshop)
INTERFACE_PRESETS = {key: presets for lab in _labs for key, presets in lab.PRESETS.items()}
INTERFACE_SCAN = {key: knob for lab in _labs for key, knob in lab.SCAN_KEYS.items()}
INTERFACE_VIEWS = {"window": "camera", "boundary": "analysis", "tirpolar": "analysis",
                   "ftir": "bench", "ghshift": "analysis", "plate": "analysis",
                   "filmcolor": "analysis", "bragg": "analysis"}
INTERFACE_ENABLED = {key: rule for lab in _labs
                     for key, rule in getattr(lab, "ENABLED", {}).items()}
