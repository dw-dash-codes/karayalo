"""Every uploaded picture is decoded and saved again.

That proves it is a real picture and removes hidden data, such as the place it was taken.
"""

import io
import uuid
import warnings

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _
from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 60_000_000
# A JPEG is made smaller while it is read. PNG and WebP photos are read at full size first, so a
# tiny file could otherwise fill the server's memory.
MAX_PIXELS_FULL_SIZE = 25_000_000
LONGEST_SIDE = 1600
ACCEPT = "image/jpeg,image/png,image/webp"

# How to turn a photo upright, by the number a camera stores with it.
Turn = Image.Transpose
TURNS = {
    2: Turn.FLIP_LEFT_RIGHT,
    3: Turn.ROTATE_180,
    4: Turn.FLIP_TOP_BOTTOM,
    5: Turn.TRANSPOSE,
    6: Turn.ROTATE_270,
    7: Turn.TRANSVERSE,
    8: Turn.ROTATE_90,
}


def open_photo(upload):
    """Return a clean, upright RGB picture, or raise ValidationError."""
    if upload.size > MAX_BYTES:
        raise ValidationError(
            _("%(name)s is larger than 12 MB. Choose a smaller photo."),
            params={"name": upload.name},
        )
    try:
        with warnings.catch_warnings():
            # Pillow only warns about very large pictures. MAX_PIXELS is checked below.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            picture = Image.open(upload, formats=["JPEG", "PNG", "WEBP"])
        limit = MAX_PIXELS if picture.format == "JPEG" else MAX_PIXELS_FULL_SIZE
        if picture.width * picture.height > limit:
            raise ValidationError(
                _("%(name)s has too many pixels. Choose a smaller photo."),
                params={"name": upload.name},
            )
        picture.draft("RGB", (LONGEST_SIDE, LONGEST_SIDE))
        colour_profile = picture.info.get("icc_profile")
        turn = picture.getexif().get(ExifTags.Base.Orientation)
        # Shrink before anything else, because each later step needs another copy in memory.
        mode = "RGBA" if picture.has_transparency_data else "RGB"
        if picture.mode != mode:
            picture = picture.convert(mode)
        picture.thumbnail((LONGEST_SIDE, LONGEST_SIDE), Image.Resampling.LANCZOS)
        if turn in TURNS:
            picture = picture.transpose(TURNS[turn])
        if picture.mode == "RGBA":
            white = Image.new("RGBA", picture.size, "white")
            picture = Image.alpha_composite(white, picture)
        picture = picture.convert("RGB")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as error:
        raise ValidationError(
            _("%(name)s could not be read. Use a JPEG, PNG or WebP photo."),
            params={"name": upload.name},
        ) from error
    picture.info = {"icc_profile": colour_profile} if colour_profile else {}
    return picture


def save_webp(picture, longest_side):
    """Return a new file with a random name, no larger than longest_side."""
    copy = picture.copy()
    copy.thumbnail((longest_side, longest_side), Image.Resampling.LANCZOS)
    data = io.BytesIO()
    copy.save(data, "WEBP", quality=80)
    return ContentFile(data.getvalue(), name=f"{uuid.uuid4().hex}.webp"), copy.size


def square(picture):
    side = min(picture.size)
    return ImageOps.fit(picture, (side, side))
