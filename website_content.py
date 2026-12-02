"""Public website content, explicitly separated from private till settings."""
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from database import connect

ASSETS = Path(__file__).parent / "assets" / "website"
IMAGE_FIELDS = {"logo": "نشان کافه", "heroMain": "تصویر اصلی", "heroSmall": "تصویر دوم",
                "heroStamp": "تصویر سوم", "about": "تصویر درباره ما"}
SECTIONS = (
    ("هویت و صفحهٔ نخست", {
        "name": "نام فارسی", "latin": "نام انگلیسی", "headline": "تیتر اصلی (چندخطی)",
        "headlineAccent": "بخش برجستهٔ تیتر", "slogan": "شعار", "welcome": "خوشامدگویی",
        "prep": "زمان آماده‌سازی (دقیقه)", "heroMainAlt": "شرح تصویر اصلی",
        "heroSmallAlt": "شرح تصویر دوم", "heroStampAlt": "شرح تصویر سوم",
    }),
    ("دربارهٔ ما", {"aboutTitle": "عنوان", "tagline": "زیرعنوان", "aboutBody": "توضیحات",
                  "aboutCaption": "زیرنویس تصویر", "aboutAlt": "شرح تصویر",
                  "aboutValues": "ویژگی‌ها، هر خط: شکلک | عنوان | متن"}),
    ("تماس و ساعت کار", {"contactTitle": "عنوان", "contactIntro": "توضیحات", "phone": "تلفن عمومی",
                         "email": "ایمیل عمومی", "address": "نشانی", "map": "پیوند نقشه (HTTPS)",
                         "hours": "هر خط: روزها | ساعت آغاز | ساعت پایان",
                         "socials": "هر خط: عنوان | شناسه | پیوند HTTPS"}),
    ("قوانین و مقررات", {"termsTitle": "عنوان", "termsUpdated": "یادداشت به‌روزرسانی",
                        "termsBody": "عنوان در خط اول هر بخش؛ بین بخش‌ها یک خط خالی",
                        "termsNote": "یادداشت پایانی"}),
    ("منو و پانوشت", {"menuTitle": "عنوان منو", "menuDescription": "توضیحات منو",
                      "footerAbout": "متن معرفی پانوشت", "footerCopyright": "متن حقوق نشر"}),
)
MULTILINE = {"headline", "welcome", "aboutBody", "aboutValues", "termsBody", "hours",
             "socials", "footerAbout", "menuDescription"}
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def original_content():
    return json.loads((ASSETS / "default-content.json").read_text(encoding="utf-8"))


def public_text(value, limit):
    if not isinstance(value, str) or len(value) > limit or any(
        ord(char) < 32 and char not in "\n\t" for char in value
    ):
        raise ValueError(f"متن نامعتبر است یا بیش از {limit} نویسه دارد.")
    return value.strip()


def https_url(value):
    parsed = urlsplit(value)
    return (parsed.scheme == "https" and bool(parsed.hostname) and
            not parsed.username and not parsed.password and
            not any(c.isspace() or c in "\\<>" for c in value))


def split_rows(value, count, label):
    rows = [tuple(cell.strip() for cell in line.split("|")) for line in value.splitlines() if line.strip()]
    if len(rows) > 20 or any(len(row) != count or not all(row) for row in rows):
        raise ValueError(f"قالب «{label}» نامعتبر است.")
    return rows


def validate_content(values):
    allowed = {key for _, section in SECTIONS for key in section}
    settings = {}
    for key, value in values.items():
        category = key.startswith(("categoryTitle:", "categoryText:"))
        if key not in allowed and not (category and 1 <= len(key.partition(":")[2]) <= 100):
            raise ValueError("فیلد محتوای سایت نامعتبر است.")
        settings[key] = public_text(value, 12000 if key in MULTILINE else 500)
    if len(settings) > 200 or not settings.get("name"):
        raise ValueError("نام فارسی کافه الزامی است. تعداد بخش‌های منو را بررسی کنید.")
    if settings.get("map") and not https_url(settings["map"]):
        raise ValueError("پیوند نقشه باید با https:// آغاز شود.")
    if settings.get("phone") and not re.fullmatch(r"[+0-9 ()-]{3,30}", settings["phone"].translate(DIGITS)):
        raise ValueError("شمارهٔ تلفن نامعتبر است.")
    if settings.get("email") and not re.fullmatch(r"[\w.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", settings["email"]):
        raise ValueError("ایمیل عمومی نامعتبر است.")
    for _, _, url in split_rows(settings.get("socials", ""), 3, "شبکه‌های اجتماعی"):
        if not https_url(url):
            raise ValueError("پیوند شبکهٔ اجتماعی باید معتبر و HTTPS باشد.")
    for _, start, end in split_rows(settings.get("hours", ""), 3, "ساعت کار"):
        if not all(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", time.translate(DIGITS)) for time in (start, end)):
            raise ValueError("ساعت آغاز و پایان را به صورت ۱۳:۰۰ وارد کنید.")
    split_rows(settings.get("aboutValues", ""), 3, "ویژگی‌ها")
    return settings


def prepare_website_image(path, slot):
    with Image.open(path) as source:
        if source.format not in {"JPEG", "PNG", "WEBP"} or source.width * source.height > 25_000_000:
            raise ValueError("عکس باید JPG، PNG یا WebP و حداکثر ۲۵ مگاپیکسل باشد.")
        image = ImageOps.exif_transpose(source)
        image.thumbnail((360, 360) if slot == "logo" else (1280, 960), Image.Resampling.LANCZOS)
        with BytesIO() as output:
            image.convert("RGBA" if slot == "logo" else "RGB").save(output, "WEBP", quality=78, method=4)
            content = output.getvalue()
    if len(content) > 600_000:
        raise ValueError("حجم عکس بهینه‌شده بیش از حد مجاز است.")
    return content


def read_content(connection):
    row = connection.execute("SELECT settings FROM website_content WHERE id = 1").fetchone()
    images = dict(connection.execute("SELECT slot, webp FROM website_images"))
    return (json.loads(row[0]) if row else None), images


def load_content():
    with closing(connect()) as connection:
        connection.execute("BEGIN")
        return read_content(connection)


def save_content(settings, images):
    settings = validate_content(settings)
    for slot, data in images.items():
        if slot not in IMAGE_FIELDS or len(data) > 600_000:
            raise ValueError("عکس سایت نامعتبر است.")
        with Image.open(BytesIO(data)) as image:
            if image.format != "WEBP" or image.width > 1280 or image.height > 960:
                raise ValueError("عکس سایت نامعتبر است.")
            image.verify()
    with closing(connect()) as connection, connection:
        connection.execute("INSERT OR REPLACE INTO website_content VALUES (1, ?)",
                           (json.dumps(settings, ensure_ascii=False),))
        connection.execute("DELETE FROM website_images")
        connection.executemany("INSERT INTO website_images VALUES (?, ?)", images.items())


def product_description(product_id):
    with closing(connect()) as connection:
        row = connection.execute("SELECT description FROM website_product_copy WHERE product_id = ?",
                                 (product_id,)).fetchone()
    return row[0] if row else ""


def save_product_description(product_id, description):
    description = public_text(description, 1000)
    with closing(connect()) as connection, connection:
        connection.execute("INSERT OR REPLACE INTO website_product_copy VALUES (?, ?)",
                           (product_id, description))
