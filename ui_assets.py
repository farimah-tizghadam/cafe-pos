"""Local fonts, Persian display helpers, and small line icons for the sales screen."""
import ctypes
import ctypes.util
import sys
from pathlib import Path
from tkinter import font

from PIL import Image, ImageDraw, ImageOps


FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
PERSIAN_DIGITS = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")


def register_vazirmatn():
    paths = sorted(FONT_DIR.glob("Vazirmatn-*.ttf"))
    try:
        if sys.platform == "win32":
            add_font = ctypes.windll.gdi32.AddFontResourceExW
            add_font.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
            for path in paths:
                add_font(str(path), 0x10, None)  # Private to this process.
        elif sys.platform.startswith("linux"):
            fontconfig = ctypes.CDLL(ctypes.util.find_library("fontconfig") or "libfontconfig.so.1")
            add_font = fontconfig.FcConfigAppFontAddFile
            add_font.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
            for path in paths:
                add_font(None, bytes(path))
    except (OSError, AttributeError):
        return  # Font selection below falls back to installed families.


def font_family(root):
    available = {name.casefold(): name for name in font.families(root)}
    for choice in ("Vazirmatn", "Tahoma", "Segoe UI", "Noto Sans Arabic", "DejaVu Sans"):
        if choice.casefold() in available:
            return available[choice.casefold()]
    return font.nametofont("TkDefaultFont", root).actual("family")


def money(value):
    return f"{value:,}".translate(PERSIAN_DIGITS) + " تومان"


def persian_digits(value):
    return str(value).translate(PERSIAN_DIGITS)


def persian_display(root):
    if root.tk.call("tk", "windowingsystem") != "x11":
        return lambda text: text

    # X11 Tk labels lack automatic Arabic shaping and bidirectional reordering.
    # Entry text stays logical so typing, clipboard and searching remain correct.
    import arabic_reshaper
    from bidi.algorithm import get_display

    return lambda text: "\n".join(
        get_display(arabic_reshaper.reshape(line), base_dir="R") for line in text.split("\n")
    )


def load_cafe_logo(database_path):
    path = Path(database_path).with_name("cafe-logo.png")
    try:
        with Image.open(path) as source:
            if source.format != "PNG" or source.width * source.height > 4_000_000:
                return None
            logo = ImageOps.contain(source.convert("RGBA"), (112, 112), Image.Resampling.LANCZOS)
        square = Image.new("RGBA", (120, 120))
        square.paste(logo, ((120 - logo.width) // 2, (120 - logo.height) // 2))
        return square
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def icon_image(name, color):
    image = Image.new("RGBA", (72, 72))
    draw = ImageDraw.Draw(image)

    def line(*points):
        draw.line([(x * 3, y * 3) for x, y in points], fill=color, width=5, joint="curve")

    def box(x1, y1, x2, y2, radius=2):
        draw.rounded_rectangle((x1*3, y1*3, x2*3, y2*3), radius*3, outline=color, width=5)

    def circle(x1, y1, x2, y2):
        draw.ellipse((x1*3, y1*3, x2*3, y2*3), outline=color, width=5)

    if name == "cup":
        line((4, 9), (4, 14), (6, 18), (14, 18), (17, 14), (17, 9), (4, 9))
        line((17, 10), (21, 10), (21, 14), (17, 15))
        line((2, 21), (21, 21))
        line((8, 3), (8, 6))
        line((13, 3), (13, 6))
    elif name in ("plus", "minus"):
        line((5, 12), (19, 12))
        if name == "plus":
            line((12, 5), (12, 19))
    elif name == "search":
        circle(3, 3, 15, 15)
        line((14, 14), (21, 21))
    elif name in ("cart", "register"):
        box(3, 7, 21, 20)
        line((7, 7), (8, 4), (16, 4), (17, 7))
        line((3, 13), (21, 13))
        line((11, 16), (14, 16))
    elif name in ("products", "tables"):
        for x in (3, 13):
            for y in (3, 13):
                box(x, y, x+7, y+7, 1)
    elif name == "report":
        line((3, 4), (3, 20), (21, 20))
        line((8, 16), (8, 12))
        line((13, 16), (13, 8))
        line((18, 16), (18, 5))
    elif name == "globe":
        circle(3, 3, 21, 21)
        circle(8, 3, 16, 21)
        line((3, 12), (21, 12))
    elif name in ("backup", "restore"):
        line((4, 15), (4, 20), (20, 20), (20, 15))
        line((12, 4), (12, 16))
        if name == "backup":
            line((8, 11), (12, 16), (16, 11))
        else:
            line((8, 8), (12, 4), (16, 8))
    elif name == "settings":
        circle(6, 6, 18, 18)
        circle(10, 10, 14, 14)
        for p1, p2 in [((12,2),(12,6)), ((12,18),(12,22)), ((2,12),(6,12)), ((18,12),(22,12))]:
            line(p1, p2)
    elif name == "theme":
        circle(6, 6, 18, 18)
        for p1, p2 in [((12,2),(12,4)), ((12,20),(12,22)), ((2,12),(4,12)), ((20,12),(22,12))]:
            line(p1, p2)
    elif name == "trash":
        line((4, 6), (20, 6))
        line((8, 6), (8, 3), (16, 3), (16, 6))
        line((6, 8), (7, 21), (17, 21), (18, 8))
        line((10, 10), (10, 17))
        line((14, 10), (14, 17))
    return image
