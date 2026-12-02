"""Regenerate the offline formula artwork after editing src.lessons."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from matplotlib.font_manager import FontProperties
from matplotlib.path import Path as MathPath
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.lessons import LESSONS


def typeset(expression):
    font = FontProperties(math_fontfamily="stix")
    outline = TextPath((0, 0), f"${expression}$", size=27, prop=font, usetex=False)
    bounds = outline.get_extents()
    transform = Affine2D().scale(1, -1).translate(1 - bounds.xmin, bounds.ymax + 1)
    commands = {MathPath.MOVETO: "M", MathPath.LINETO: "L", MathPath.CURVE3: "Q",
                MathPath.CURVE4: "C", MathPath.CLOSEPOLY: "Z"}
    parts = []
    for coords, cmd in outline.iter_segments(transform=transform, simplify=False):
        parts.append(commands[cmd] + (" ".join(f"{v:.3f}" for v in coords) if cmd != MathPath.CLOSEPOLY else ""))
    width, height = bounds.width + 2, bounds.height + 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.3f}" height="{height:.3f}" '
            f'viewBox="0 0 {width:.3f} {height:.3f}"><path fill="white" d="{" ".join(parts)}"/></svg>').encode("ascii")


if __name__ == "__main__":
    output = ROOT / "src" / "assets" / "formulas.zip"
    output.parent.mkdir(exist_ok=True)
    expressions = {formula for lesson in LESSONS.values() for formula, _ in lesson.formulas}
    artwork = BytesIO()
    with ZipFile(artwork, "w") as archive:
        for expr in sorted(expressions):
            key = sha256(expr.encode("utf-8")).hexdigest()
            archive.writestr(ZipInfo(key), typeset(expr), compress_type=ZIP_DEFLATED)
    output.write_bytes(artwork.getvalue())
    print(f"Typeset {len(expressions)} expressions into {output.name}.")
