"""Pure image pipeline: validate → drop ALL metadata → re-encode → variants.

Metadata is removed by construction, not by deleting tags: we decode pixels, apply the EXIF
orientation, and save fresh files without passing any `exif`/`icc_profile`, so GPS coordinates,
camera serials and embedded thumbnails cannot survive. Only JPEG/PNG/WebP are accepted; anything
else (SVG, GIF, HEIC, PDFs disguised as images…) is rejected by *content*, not by extension.
"""

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

ACCEPTED = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
CONTENT_TYPES = tuple(ACCEPTED.values())


class ImageRejected(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Variant:
    name: str
    data: bytes
    width: int
    height: int
    content_type: str
    ext: str


@dataclass(frozen=True)
class Processed:
    width: int
    height: int
    sha256: bytes
    variants: list[Variant]


# (name, kind, width, height) — kind: "w" = fit width, "cover" = crop to exact size
_PHOTO = [
    ("w480", "w", 480, 0),
    ("w960", "w", 960, 0),
    ("w1600", "w", 1600, 0),
    ("og", "cover", 1200, 630),
]
RECIPES: dict[str, list[tuple[str, str, int, int]]] = {
    "shop_logo": [("sq128", "cover", 128, 128), ("sq256", "cover", 256, 256)],
    "shop_cover": _PHOTO,
    "shop_photo": _PHOTO,
    "listing_photo": _PHOTO,
    "post_photo": _PHOTO,
    "arrival_photo": _PHOTO,
    "story_photo": _PHOTO,
    "inspection_photo": _PHOTO,
    "request_photo": [("w480", "w", 480, 0), ("w1600", "w", 1600, 0)],
    "evidence": [("w480", "w", 480, 0), ("w1600", "w", 1600, 0)],
    "message_photo": [("w480", "w", 480, 0), ("w1600", "w", 1600, 0)],
    "receipt": [("w480", "w", 480, 0), ("w1600", "w", 1600, 0)],
}


def _flatten(img: Image.Image) -> Image.Image:
    """Opaque RGB for JPEG output (transparent areas become white)."""
    if img.mode == "RGB":
        return img
    rgba = img.convert("RGBA")
    bg = Image.new("RGB", rgba.size, (255, 255, 255))
    bg.paste(rgba, mask=rgba.getchannel("A"))
    return bg


def _encode_webp(img: Image.Image) -> bytes:
    out = io.BytesIO()
    mode = "RGBA" if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info else "RGB"
    img.convert(mode).save(out, format="WEBP", quality=80, method=4)
    return out.getvalue()


def _encode_jpeg(img: Image.Image) -> bytes:
    out = io.BytesIO()
    _flatten(img).save(out, format="JPEG", quality=82, optimize=True, progressive=True)
    return out.getvalue()


def process_image(data: bytes, purpose: str, *, max_pixels: int) -> Processed:
    recipe = RECIPES.get(purpose)
    if recipe is None:
        raise ImageRejected("media.invalid_purpose")
    try:
        with Image.open(io.BytesIO(data), formats=list(ACCEPTED)) as probe:
            fmt, (w, h) = probe.format, probe.size
        if fmt not in ACCEPTED:
            raise ImageRejected("media.invalid_image")
        if w * h > max_pixels:
            raise ImageRejected("media.too_many_pixels")
        with Image.open(io.BytesIO(data), formats=list(ACCEPTED)) as raw:
            raw.seek(0)  # animated PNG/WebP: first frame only
            raw.load()
            img = ImageOps.exif_transpose(raw) or raw.copy()
    except ImageRejected:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as exc:
        raise ImageRejected("media.invalid_image") from exc

    img.info.clear()
    width, height = img.size
    variants: list[Variant] = []
    seen_widths: set[int] = set()
    for name, kind, tw, th in recipe:
        if kind == "w":
            target_w = min(tw, width)  # never upscale
            if target_w in seen_widths:
                continue
            seen_widths.add(target_w)
            scaled = (
                img
                if target_w == width
                else img.resize(
                    (target_w, round(height * target_w / width)), Image.Resampling.LANCZOS
                )
            )
            variants.append(
                Variant(
                    name, _encode_webp(scaled), scaled.width, scaled.height, "image/webp", "webp"
                )
            )
        elif name == "og":
            if width < 600 or height < 315:  # too small to be a useful link preview
                continue
            crop = ImageOps.fit(img, (tw, th), Image.Resampling.LANCZOS)
            variants.append(Variant("og", _encode_jpeg(crop), tw, th, "image/jpeg", "jpg"))
        else:  # square-ish cover crop (logos)
            crop = ImageOps.fit(img, (tw, th), Image.Resampling.LANCZOS)
            variants.append(Variant(name, _encode_webp(crop), tw, th, "image/webp", "webp"))
    return Processed(width, height, hashlib.sha256(data).digest(), variants)
