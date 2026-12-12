"""Interface shared by experiments. Numerical models do not import Qt."""

from dataclasses import dataclass, field
from typing import Callable

import numpy as np


@dataclass(frozen=True)
class Knob:
    key: str
    label: str
    unit: str
    low: float
    high: float
    step: float
    initial: float
    choices: tuple[str, ...] = ()

    @property
    def decimals(self):
        return len(str(self.step).partition(".")[2].rstrip("0"))


def choice(key, label, values, default=0):
    return Knob(key, label, "", 0, len(values) - 1, 1, default, tuple(values))


@dataclass
class Panel:
    data: np.ndarray
    name: str
    xlim: tuple
    ylim: tuple
    xunit: str
    yunit: str
    palette: str = "intensity"
    paths: list = field(default_factory=list)
    equal: bool = False
    pick_x: str | None = None  # Physical x coordinate controls this knob when set.
    pick_y: str | None = None
    probes: list = field(default_factory=list)  # (label, physical x, physical y)
    # Row zero is the bottom of a physical Cartesian image.


@dataclass
class Trace:
    x: np.ndarray
    curves: list
    title: str
    xlabel: str
    ylabel: str
    marker: float | None = None
    pick_x: str | None = None
    marks: list = field(default_factory=list)


@dataclass
class Result:
    panels: list[Panel]
    trace: Trace
    readings: list[tuple[str, str]]
    scale: str = "强度灰度图 · 平方根显示"


@dataclass(frozen=True)
class Experiment:
    key: str
    name: str
    source: str
    description: str
    question: str
    equation: str
    assumption: str
    knobs: tuple
    solve: Callable

    def defaults(self):
        return {k.key: k.initial for k in self.knobs}


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    english: str
    chapters: str
    experiments: tuple = field(default_factory=tuple)


def axes(xmax, ymax, nx=721, ny=221):
    return np.linspace(-xmax, xmax, nx), np.linspace(-ymax, ymax, ny)


def panel(image, name, x, y, xunit="mm", yunit="mm", palette="intensity"):
    return Panel(
        np.asarray(image), name, (x[0], x[-1]), (y[0], y[-1]), xunit, yunit, palette
    )


def wave_knob():
    return Knob("w", "波长 λ", "nm", 420, 680, 1, 532)
