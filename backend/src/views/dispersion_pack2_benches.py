"""Schematic optical trains for dispersion_pack2 experiments."""


def _scene(key, parts, labels, wavelength):
    def build(s, values, result):
        s.part("source", -3.0, labels[0])
        s.beam(-3.0, -1.0, .9)
        for x, kind, label in parts:
            s.part(kind, x, label)
            if kind != "detector":
                s.beam(x-.7, x+.7, .85)
        s.beam(parts[-1][0]+.7, 3.0, .9)
        s.screen(3.1, result.panels[0], labels[1], width=2.5, height=1.5)
        return "屏幕显示当前模型的二维结果。"
    return build


SCENES = {
    "prism_sellmeier": _scene("prism_sellmeier", [(-.1, "prism", "色散棱镜")], ("白光源", "分色观察屏"), "w"),
    "achromatic_doublet": _scene("achromatic_doublet", [(-.2, "lens", "双胶合透镜")], ("宽带光源", "色焦观察屏"), "w"),
    "fts_spectrometer": _scene("fts_spectrometer", [(-1.2, "splitter", "分束器"), (.4, "mirror", "移动反射镜"), (1.1, "mirror", "参考反射镜")], ("光源", "干涉与光谱屏"), "w_zoom"),
    "voigt_broadening": _scene("voigt_broadening", [(-.2, "cell", "吸收气室"), (1.0, "detector", "谱线探测器")], ("钠谱线源", "Voigt 线型屏"), None),
}
