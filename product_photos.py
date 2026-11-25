from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageOps


def prepare_product_photo(path):
    """Normalize a selected image to a bounded JPEG before saving it in SQLite."""
    with Image.open(path) as source:
        if source.width * source.height > 25_000_000:
            raise ValueError("ابعاد عکس بیش از حد بزرگ است.")
        source.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
        image = ImageOps.exif_transpose(source).convert("RGBA")

    background = Image.new("RGB", image.size, "white")
    background.paste(image, mask=image.getchannel("A"))
    with BytesIO() as output:
        background.save(output, "JPEG", quality=82, optimize=True)
        data = output.getvalue()
    if len(data) > 512 * 1024:
        raise ValueError("حجم عکس بیش از حد بزرگ است.")
    return sha256(data).hexdigest(), data
