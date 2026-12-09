import io

import pytest
from app.modules.media.service.images import ImageRejected, process_image
from PIL import Image

from tests.conftest import make_image

MAX = 50_000_000


def _open(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def test_input_really_has_gps_so_the_strip_test_is_meaningful() -> None:
    img = _open(make_image(gps=True))
    assert img.getexif().get_ifd(0x8825) and img.getexif().get(0x010F) == "TestCam"


def test_all_metadata_is_gone_from_every_variant() -> None:
    out = process_image(make_image(gps=True), "shop_cover", max_pixels=MAX)
    assert out.variants
    for v in out.variants:
        img = _open(v.data)
        assert not img.getexif(), v.name
        assert not img.getexif().get_ifd(0x8825), v.name
        assert b"TestCam" not in v.data and b"Exif" not in v.data[:200]
        assert "exif" not in img.info and "icc_profile" not in img.info


def test_cover_variants_sizes_and_og_card() -> None:
    out = process_image(make_image((3000, 2000)), "shop_cover", max_pixels=MAX)
    by = {v.name: v for v in out.variants}
    assert [by[n].width for n in ("w480", "w960", "w1600")] == [480, 960, 1600]
    assert by["w480"].height == 320
    og = by["og"]
    assert (og.width, og.height, og.content_type) == (1200, 630, "image/jpeg")
    assert len(og.data) < 300_000  # WhatsApp drops link-preview images above ~300 KB
    assert all(_open(v.data).format == ("JPEG" if v.name == "og" else "WEBP") for v in out.variants)
    assert (out.width, out.height) == (3000, 2000)


def test_never_upscales_small_images() -> None:
    out = process_image(make_image((500, 400)), "shop_photo", max_pixels=MAX)
    assert max(v.width for v in out.variants if v.name != "og") == 500
    assert "og" not in {v.name for v in out.variants}  # too small to be a useful preview
    assert len({v.width for v in out.variants}) == len(out.variants)  # no duplicate sizes


def test_exif_orientation_is_applied_not_just_dropped() -> None:
    # 6 = "rotate 90° CW to display": a 400x200 file must come out portrait (200x400).
    out = process_image(make_image((400, 200), orientation=6), "shop_photo", max_pixels=MAX)
    assert (out.width, out.height) == (200, 400)
    assert (out.variants[0].width, out.variants[0].height) == (200, 400)


def test_logo_variants_are_square_and_keep_transparency() -> None:
    png = make_image((300, 200), "PNG", mode="RGBA", color=(0, 0, 0, 0))
    out = process_image(png, "shop_logo", max_pixels=MAX)
    assert {(v.name, v.width, v.height) for v in out.variants} == {
        ("sq128", 128, 128),
        ("sq256", 256, 256),
    }
    assert _open(out.variants[0].data).mode == "RGBA"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"not an image at all", "media.invalid_image"),
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
            "media.invalid_image",
        ),
        (b"%PDF-1.7 fake", "media.invalid_image"),
        (make_image((50, 50), "GIF", mode="P"), "media.invalid_image"),
        (make_image((50, 50), "BMP"), "media.invalid_image"),
        (make_image()[:200], "media.invalid_image"),  # truncated
    ],
)
def test_rejects_by_content_not_extension(data: bytes, code: str) -> None:
    with pytest.raises(ImageRejected) as exc:
        process_image(data, "shop_photo", max_pixels=MAX)
    assert exc.value.code == code


def test_decompression_bomb_guard() -> None:
    with pytest.raises(ImageRejected) as exc:
        process_image(make_image((2000, 2000)), "shop_photo", max_pixels=1_000_000)
    assert exc.value.code == "media.too_many_pixels"


def test_unknown_purpose_and_hash() -> None:
    with pytest.raises(ImageRejected):
        process_image(make_image(), "nonsense", max_pixels=MAX)
    data = make_image()
    import hashlib

    assert process_image(data, "shop_photo", max_pixels=MAX).sha256 == hashlib.sha256(data).digest()
