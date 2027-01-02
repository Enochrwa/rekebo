"""A 1080x1920 picture for a WhatsApp status (S31-03), drawn in the Imigongo style: a ridge of
triangles in the ink, plaster and ochre of the wall art. No person's name or number appears."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1080, 1920
INK, PLASTER, OCHRE, SUN = (23, 19, 15), (246, 245, 241), (180, 54, 31), (224, 161, 27)


@dataclass(frozen=True)
class CardText:
    eyebrow: str
    title: str
    shop: str
    address: str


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


def _ridge(draw: ImageDraw.ImageDraw, top: int, height: int = 72, tooth: int = 90) -> None:
    for i, x in enumerate(range(0, W, tooth)):
        colour = OCHRE if i % 2 == 0 else SUN
        draw.polygon([(x, top + height), (x + tooth / 2, top), (x + tooth, top + height)], colour)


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
    draw = ImageDraw.Draw(img)
    big, mid, small = _font(76), _font(44), _font(34)
    draw.text((72, 110), "REKEBO", font=mid, fill=PLASTER)
    draw.text((72, 180), text.eyebrow, font=small, fill=SUN)
    _ridge(draw, 250)
    top, height = 360, 980
    count = max(1, min(len(photos), 2))
    each = (height - (count - 1) * 16) // count
    for i, data in enumerate(photos[:2]):
        with Image.open(BytesIO(data)) as raw:
            fitted = ImageOps.fit(raw.convert("RGB"), (W - 144, each), Image.Resampling.LANCZOS)
        y = top + i * (each + 16)
        img.paste(fitted, (72, y))
        if i < len(labels):
            size = draw.textlength(labels[i], font=small)
            draw.rectangle((72, y, 72 + size + 40, y + 62), fill=PLASTER)
            draw.text((92, y + 12), labels[i], font=small, fill=INK)
    y = top + height + 60
    for line in _wrap(draw, text.title, big, W - 144, 3):
        draw.text((72, y), line, font=big, fill=PLASTER)
        y += 94
    for line in _wrap(draw, text.shop, mid, W - 144, 1):
        draw.text((72, y + 24), line, font=mid, fill=SUN)
    draw.text((72, 1750), text.address, font=small, fill=PLASTER)
    _ridge(draw, H - 72)
    out = BytesIO()
    img.save(out, format="JPEG", quality=86, optimize=True)
    return out.getvalue()
