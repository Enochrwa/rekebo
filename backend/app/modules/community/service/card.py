"""A 1080x1920 picture for a WhatsApp status (S31-03), drawn in the Ubudozi style: the shop's own
hills (the same ones its web page draws), a stitched path over them and a stitched frame. No
person's name or number appears."""

import itertools
import math
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.modules.community.service.hills import BOX_HEIGHT, BOX_WIDTH, STRETCH, hill_scene

W, H = 1080, 1920
INK, PAPER, THREAD, SUN = (20, 33, 61), (251, 248, 242), (232, 69, 107), (242, 169, 0)
HILLS = ((108, 133, 204), (58, 91, 176), (42, 65, 127))


@dataclass(frozen=True)
class CardText:
    eyebrow: str
    title: str
    shop: str
    address: str
    seed: str = "rekebo"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _stitches(
    draw: ImageDraw.ImageDraw, points: list[tuple[float, float]], width: int = 10
) -> None:
    """Running stitches along a line: 34 px of thread, 22 px of gap."""
    carried = 0.0
    for (x1, y1), (x2, y2) in itertools.pairwise(points):
        length = math.hypot(x2 - x1, y2 - y1)
        if not length:
            continue
        at = -carried
        while at < length:
            start, end = max(at, 0.0), min(at + 34, length)
            if end > start:
                draw.line(
                    [
                        (x1 + (x2 - x1) * start / length, y1 + (y2 - y1) * start / length),
                        (x1 + (x2 - x1) * end / length, y1 + (y2 - y1) * end / length),
                    ],
                    fill=THREAD,
                    width=width,
                )
            at += 56
        carried = (carried + length) % 56


def _horizon(seed: str, height: int) -> Image.Image:
    scene = hill_scene(seed)
    k = W / BOX_WIDTH
    picture = Image.new("RGB", (W, height), INK)
    draw = ImageDraw.Draw(picture)
    dy = height - BOX_HEIGHT * k

    def oval(cx: float, cy: float, rx: float, ry: float, fill: tuple[int, int, int]) -> None:
        box = ((cx - rx) * k, dy + (cy - ry) * k, (cx + rx) * k, dy + (cy + ry) * k)
        draw.ellipse(box, fill=fill)

    sun = scene.sun
    oval(sun.cx, sun.cy, sun.r, sun.r, SUN)
    for colour, layer in zip(HILLS, scene.layers, strict=True):
        for hill in layer.hills:
            oval(hill.cx, hill.cy, hill.r * STRETCH, hill.r, colour)
        draw.rectangle((0, dy + layer.base * k, W, height), fill=colour)
    _stitches(draw, [(x * k, dy + y * k) for x, y in scene.trail])
    return picture


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: object, width: int, lines: int) -> list[str]:
    out: list[str] = []
    for word in text.split():
        trial = f"{out[-1]} {word}" if out else word
        if out and draw.textlength(trial, font=font) <= width:  # type: ignore[arg-type]
            out[-1] = trial
        else:
            out.append(word)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1].rstrip(".,;:") + "…"
    # A single word wider than the card is cut rather than drawn off the edge.
    for i, line in enumerate(out):
        while len(line) > 1 and draw.textlength(line, font=font) > width:  # type: ignore[arg-type]
            line = line[:-2] + "…"
        out[i] = line
    return out


def render(text: CardText, photos: list[bytes], labels: list[str]) -> bytes:
    img = Image.new("RGB", (W, H), INK)
    img.paste(_horizon(text.seed, 420), (0, H - 420))
    draw = ImageDraw.Draw(img)
    big, mid, small = _font(76), _font(44), _font(34)
    draw.text((72, 110), "Rekebo", font=mid, fill=PAPER)
    draw.text((72, 180), text.eyebrow, font=small, fill=SUN)
    _stitches(draw, [(72, 270), (W - 72, 270)])
    top, height = 330, 900
    count = max(1, min(len(photos), 2))
    each = (height - (count - 1) * 16) // count
    for i, data in enumerate(photos[:2]):
        with Image.open(BytesIO(data)) as raw:
            fitted = ImageOps.fit(raw.convert("RGB"), (W - 144, each), Image.Resampling.LANCZOS)
        y = top + i * (each + 16)
        img.paste(fitted, (72, y))
        if i < len(labels):
            size = draw.textlength(labels[i], font=small)
            draw.rectangle((72, y, 72 + size + 40, y + 62), fill=PAPER)
            draw.text((92, y + 12), labels[i], font=small, fill=INK)
    y = top + height + 40
    for line in _wrap(draw, text.title, big, W - 144, 3):
        draw.text((72, y), line, font=big, fill=PAPER)
        y += 94
    for line in _wrap(draw, text.shop, mid, W - 144, 1):
        draw.text((72, y + 24), line, font=mid, fill=SUN)
    size = draw.textlength(text.address, font=small)
    draw.rounded_rectangle((56, 1808, 88 + size, 1872), radius=18, fill=PAPER)
    draw.text((72, 1818), text.address, font=small, fill=INK)
    out = BytesIO()
    img.save(out, format="JPEG", quality=86, optimize=True)
    return out.getvalue()
