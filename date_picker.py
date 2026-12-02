"""A Saturday-first Persian calendar for editable report dates."""
from datetime import date

import jdatetime
from tkinter import ttk

from jalali_calendar import format_date, parse_date
from ui_assets import persian_digits, persian_display
from ui_theme import Window

MONTHS = ("فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند")


def pick_date(parent, entry):
    try:
        selected = parse_date(entry.get())
    except ValueError:
        selected = date.today()
    initial = jdatetime.date.fromgregorian(date=selected)
    year, month = initial.year, initial.month
    window = Window(parent)
    window.title("انتخاب تاریخ شمسی")
    window.resizable(False, False)
    display = persian_display(window)
    frame = ttk.Frame(window, padding=14)
    frame.pack(fill="both", expand=True)
    for column in range(7):
        frame.columnconfigure(column, weight=1)
    heading = ttk.Label(frame, anchor="center")
    heading.grid(row=0, column=1, columnspan=5, sticky="ew")

    def move_month(offset):
        nonlocal year, month
        year, month_index = divmod(year * 12 + month - 1 + offset, 12)
        month = month_index + 1
        render()

    def choose(day):
        entry.delete(0, "end")
        entry.insert(0, format_date(jdatetime.date(year, month, day).togregorian()))
        window.destroy()
        entry.focus_set()

    ttk.Button(frame, text="‹", width=4, command=lambda: move_month(1)).grid(row=0, column=0)
    ttk.Button(frame, text="›", width=4, command=lambda: move_month(-1)).grid(row=0, column=6)
    for index, weekday in enumerate(("ش", "ی", "د", "س", "چ", "پ", "ج")):
        ttk.Label(frame, text=display(weekday), anchor="center").grid(
            row=1, column=6-index, sticky="ew", pady=(8, 3))
    days = []

    def render():
        heading.configure(text=display(f"{MONTHS[month - 1]} {persian_digits(year)}"))
        for button in days:
            button.destroy()
        days.clear()
        first = jdatetime.date(year, month, 1)
        count = 31 if month <= 6 else 30 if month < 12 or first.isleap() else 29
        offset = (first.togregorian().weekday() + 2) % 7
        for day in range(1, count + 1):
            row, column = divmod(offset + day - 1, 7)
            button = ttk.Button(frame, text=persian_digits(day), width=4,
                                command=lambda chosen=day: choose(chosen))
            button.grid(row=row + 2, column=6-column, sticky="ew", padx=2, pady=2)
            days.append(button)
        for row in range(2, 8):
            frame.rowconfigure(row, minsize=34)

    render()
    window.bind("<Escape>", lambda _event: window.destroy())
    window.grab_set()
