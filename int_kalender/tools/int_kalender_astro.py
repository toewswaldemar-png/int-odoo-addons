import base64
import binascii
import json
import re
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from PIL import Image

SCHEMA_VERSION = 2
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_IMAGE_PIXELS = 30_000_000


def image_asset(value, stem, *, verify=False):
    """Return the relative path in the Astro project and the bytes of the uploaded image.

    :param value: the base64 value of the image field
    :param stem: the path without the extension, which is taken from the format of the image
    :param verify: decode the whole image, so that a truncated file is found on upload and not in the export
    :raise ValueError: if the value is not a JPEG, PNG or WebP within the size limits
    """
    try:
        if len(value) > (MAX_IMAGE_BYTES + 2) // 3 * 4:
            raise ValueError("image too large")  # noqa: TRY301
        content = base64.b64decode(value, validate=True)
        if len(content) > MAX_IMAGE_BYTES:
            raise ValueError("image too large")  # noqa: TRY301
        with Image.open(BytesIO(content)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS or image.format not in FORMATS:
                raise ValueError("unsupported image size or format")  # noqa: TRY301
            extension = FORMATS[image.format]
            if verify:
                image.load()
    except (OSError, ValueError, TypeError, binascii.Error, Image.DecompressionBombError) as error:
        raise ValueError("invalid calendar image") from error
    return f"{stem}.{extension}", content


def text_lines(value):
    """Return the lines of the text without the empty ones, each stripped."""
    return [line.strip() for line in (value or "").splitlines() if line.strip()]


def text_paragraphs(value):
    """Return the paragraphs of the text, which an empty line separates, each as its stripped lines."""
    value = (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    return ["\n".join(text_lines(part)) for part in re.split(r"\n[ \t]*\n+", value) if part.strip()]


def json_bytes(payload):
    """Return the payload as indented UTF-8 JSON."""
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def astro_zip(payload, assets):
    """Return the ZIP with the data file and the images, laid out like an Astro project."""
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        archive.writestr("src/data/odoo-export.json", json_bytes(payload), compress_type=ZIP_DEFLATED)
        for path, content in assets.items():
            archive.writestr(f"public/{path}", content, compress_type=ZIP_STORED)
    return output.getvalue()
