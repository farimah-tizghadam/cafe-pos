"""Convert dates at the display boundary. SQLite uses Gregorian local time."""
from datetime import date, datetime
import re

import jdatetime

from ui_assets import persian_digits

_ASCII_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_date(value):
    value = value.strip().translate(_ASCII_DIGITS)
    if not re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", value):
        raise ValueError("Expected YYYY/MM/DD")
    return jdatetime.date(*map(int, value.split("/"))).togregorian()


def format_date(value):
    day = jdatetime.date.fromgregorian(date=value)
    return persian_digits(f"{day.year:04d}/{day.month:02d}/{day.day:02d}")


def format_timestamp(value):
    if not value:
        return "—"
    try:
        timestamp = datetime.fromisoformat(str(value))
    except ValueError:
        # Legacy imports may contain an unparseable value. Preserve it for review.
        return persian_digits(value)
    formatted = format_date(timestamp.date())
    if isinstance(value, date) and not isinstance(value, datetime) or len(str(value)) == 10:
        return formatted
    return formatted + " " + persian_digits(timestamp.strftime("%H:%M:%S"))
