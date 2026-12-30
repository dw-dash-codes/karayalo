"""The demo uses the photos that come with the site. See static/img/photos/CREDITS.md."""

import io
from functools import cache
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

FOLDER = Path(__file__).resolve().parent.parent / "static" / "img" / "photos"


@cache
def prepared(name):
    """The whole photo and a closer look, as JPEG files."""
    with Image.open(FOLDER / f"{name}.webp") as picture:
        whole = picture.convert("RGB")
    width, height = whole.size
    closer = whole.crop((width // 5, height // 5, width * 4 // 5, height * 4 // 5))
    files = []
    for picture in (whole, closer):
        data = io.BytesIO()
        picture.save(data, "JPEG", quality=92)
        files.append(data.getvalue())
    return files


def photos(name):
    """As if someone had just chosen these photos in the browser."""
    return [SimpleUploadedFile(f"{name}.jpg", data) for data in prepared(name)]
