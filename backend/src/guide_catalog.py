from .experiments import guide_modes, resonance_lab


GROUPS = (("波导与模式", ("slab", "rect_guide", "coupler")),
          ("谐振腔", ("rect_cavity", "cavity_decay", "dual_cavity", "ring")))
PRESETS = guide_modes.PRESETS | resonance_lab.PRESETS
ENABLED = guide_modes.ENABLED | resonance_lab.ENABLED
SCAN_KEYS = guide_modes.SCAN_KEYS | resonance_lab.SCAN_KEYS | {
    "cavity_decay": lambda v: "time" if v["mode"] else ("fA", "fB")[int(v["cursor"])],
    "dual_cavity": lambda v: "time" if v["mode"] else "delta",
}
VIEWS = {"slab": "analysis", "coupler": "bench", "rect_guide": "analysis",
         "ring": "analysis", "rect_cavity": "volume", "cavity_decay": "analysis",
         "dual_cavity": "analysis"}


def peak_mode(params, frequency):
    frequencies = resonance_lab.rect_frequencies(params)
    nearest = min(abs(frequencies-frequency))
    # A single ideal line can contain several degenerate modes. Successive
    # clicks at the same frequency cycle through all the corresponding fields.
    group = [i for i, f in enumerate(frequencies) if abs(f-frequency) <= nearest+1e-7]
    current = int(params["mode"])
    return group[(group.index(current)+1) % len(group)] if current in group else group[0]


def restore_legacy_settings(key, saved, values):
    if key == "slab" and "mode" not in saved:
        values["mode"] = 1
    elif key == "coupler" and "model" not in saved:
        values["model"] = 1
