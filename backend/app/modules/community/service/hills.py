"""The Rekebo horizon, ported from packages/design-tokens/src/hills.ts so the share picture shows
the same hills as the shop's page. tests/community/test_hills.py pins the two together."""

import math
from dataclasses import dataclass

BOX_WIDTH, BOX_HEIGHT, STRETCH = 400, 160, 2


@dataclass(frozen=True)
class Hill:
    cx: int
    cy: int
    r: int


@dataclass(frozen=True)
class Layer:
    base: int
    hills: list[Hill]


@dataclass(frozen=True)
class Scene:
    sun: Hill
    layers: list[Layer]
    trail: list[tuple[int, int]]


def hill_scene(seed: str) -> Scene:
    h = 2166136261
    for char in seed:
        h = ((h ^ ord(char)) * 16777619) & 0xFFFFFFFF

    def roll(low: int, high: int) -> int:
        nonlocal h
        h = (h * 1664525 + 1013904223) & 0xFFFFFFFF
        return low + ((h * (high - low + 1)) >> 32)

    sun = Hill(roll(250, 350), roll(30, 48), 18)
    layers = []
    for i, top in enumerate((72, 100, 128)):
        hills = []
        x = roll(-40, 20)
        while x < 440:
            r = roll(80, 140) - i * 8
            hills.append(Hill(x, top + r - roll(0, 30), r))
            x += roll(150, 240)
        layers.append(Layer(top + 26, hills))
    start = roll(40, 170)
    trail = []
    for i in range(5):
        sway = roll(-34, 34) if 0 < i < 4 else 0
        x = math.floor(start + (sun.cx - start) * i / 4 + 0.5) + sway
        trail.append((x, math.floor(156 - 18.5 * i + 0.5)))
    return Scene(sun, layers, trail)
