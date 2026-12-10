"""Shared styling, window geometry and dialogs for the desktop application."""
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from database import get_database_path
from ui_assets import font_family, persian_display
from ui_palette import CREAM, WHITE, SOFT, TEXT, MUTED, LINE, FOREST, ON_FOREST, FOREST_HOVER, DANGER


def preference_path():
    return get_database_path().with_name("appearance.txt")


def load_theme():
    try:
        return "Dark" if preference_path().read_text(encoding="utf-8").strip() == "Dark" else "Light"
    except (OSError, UnicodeError):
        return "Light"


def color(pair):
    return pair[ctk.get_appearance_mode() == "Dark"]


def apply_theme(root, mode, persist=False):
    old_mode = ctk.get_appearance_mode()
    ctk.set_appearance_mode(mode)
    if mode != old_mode:
        old_index, new_index = old_mode == "Dark", mode == "Dark"
        palette = (CREAM, WHITE, SOFT, TEXT, MUTED, LINE, FOREST, ON_FOREST, DANGER)
        remap = {pair[old_index]: pair[new_index] for pair in reversed(palette)}

        def refresh_classic(parent):
            for widget in parent.winfo_children():
                if isinstance(widget, (Window, Label, Frame, Listbox, Text)):
                    for key in ("background", "foreground", "selectbackground", "selectforeground",
                                "highlightbackground", "insertbackground"):
                        if key in widget.keys():
                            current = widget.cget(key)
                            if key == "selectforeground":
                                widget.configure(selectforeground=color(ON_FOREST))
                            elif current in remap:
                                widget.configure(**{key: remap[current]})
                    if isinstance(widget, Window):
                        widget.update_titlebar()
                refresh_classic(widget)

        refresh_classic(root)
    family = font_family(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    styles = {
        ".": dict(background=color(CREAM), foreground=color(TEXT), font=(family, 11),
                  bordercolor=color(LINE), lightcolor=color(LINE), darkcolor=color(LINE),
                  troughcolor=color(CREAM), selectbackground=color(FOREST), selectforeground=color(ON_FOREST)),
        "TNotebook": dict(background=color(CREAM), tabposition="ne"),
        "TNotebook.Tab": dict(background=color(SOFT), foreground=color(TEXT),
                              padding=(10, 7)),
        "TFrame": dict(background=color(CREAM)),
        "TLabelframe": dict(background=color(CREAM), padding=8),
        "TLabelframe.Label": dict(background=color(CREAM), foreground=color(MUTED)),
        "TButton": dict(background=color(SOFT), foreground=color(TEXT), padding=(12, 6), relief="flat"),
        "Primary.TButton": dict(background=color(FOREST), foreground=color(ON_FOREST)),
        "Danger.TButton": dict(background=color(SOFT), foreground=color(DANGER)),
        "TEntry": dict(fieldbackground=color(WHITE), insertcolor=color(TEXT), padding=5),
        "TCombobox": dict(fieldbackground=color(WHITE), background=color(SOFT), padding=4,
                         arrowcolor=color(TEXT)),
        "Treeview": dict(fieldbackground=color(WHITE), background=color(WHITE),
                         foreground=color(TEXT), rowheight=max(30, round(root.winfo_fpixels("24p")))),
        "Treeview.Heading": dict(background=color(SOFT), foreground=color(TEXT), padding=5,
                                 font=(family, 10, "bold")),
        "TScrollbar": dict(background=color(SOFT), arrowcolor=color(TEXT)),
    }
    for name, options in styles.items():
        style.configure(name, **options)
    style.map("TButton", background=[("pressed", color(LINE)), ("active", color(WHITE))],
              foreground=[("disabled", color(MUTED))])
    style.map("Primary.TButton", background=[("active", color(FOREST_HOVER))])
    style.map("TNotebook.Tab", background=[("selected", color(FOREST)), ("active", color(WHITE))],
              foreground=[("selected", color(ON_FOREST)), ("active", color(TEXT))])
    style.map("TEntry", fieldbackground=[("readonly", color(WHITE))])
    style.map("TCombobox", fieldbackground=[("readonly", color(WHITE))],
              foreground=[("readonly", color(TEXT))], selectbackground=[("readonly", color(WHITE))],
              selectforeground=[("readonly", color(TEXT))])
    style.map("Treeview", background=[("selected", color(FOREST))],
              foreground=[("selected", color(ON_FOREST))])
    root.option_add("*TCombobox*Listbox.background", color(WHITE))
    root.option_add("*TCombobox*Listbox.foreground", color(TEXT))
    root.option_add("*TCombobox*Listbox.selectBackground", color(FOREST))
    root.option_add("*TCombobox*Listbox.selectForeground", color(ON_FOREST))
    root.option_add("*TCombobox*Listbox.font", (family, 11))
    if persist:
        path = preference_path()
        try:
            with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as file:
                file.write(mode + "\n")
            try:
                os.replace(file.name, path)
            finally:
                Path(file.name).unlink(missing_ok=True)
        except OSError:
            # The active theme still works if local preferences cannot be saved.
            pass


class Window(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent, background=color(CREAM))
        self.initial_size = (0, 0)
        self.parent_window = parent.winfo_toplevel()
        if self.parent_window.winfo_viewable():
            self.transient(self.parent_window)
        self.after_idle(self.center)

    def geometry(self, new_geometry=None):
        if new_geometry and (match := re.match(r"^(\d+)x(\d+)", new_geometry)):
            self.initial_size = tuple(map(int, match.groups()))
        return super().geometry(new_geometry)

    def center(self):
        if not self.winfo_exists():
            return
        self.update_idletasks()
        if not self.winfo_exists():
            return
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        min_w, min_h = self.minsize()
        width = min(max(min_w, self.initial_size[0], self.winfo_reqwidth()), max(300, screen_w - 32))
        height = min(max(min_h, self.initial_size[1], self.winfo_reqheight()), max(250, screen_h - 100))
        self.minsize(min(min_w, width), min(min_h, height))
        parent = self.parent_window
        if parent.winfo_viewable():
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        else:
            x, y = (screen_w - width) // 2, (screen_h - height) // 2
        x = max(0, min(x, screen_w - width - 16))
        y = max(0, min(y, screen_h - height - 90))
        super().geometry(f"{width}x{height}+{x}+{y}")
        self.update_titlebar()

    def update_titlebar(self):
        if sys.platform == "win32" and sys.getwindowsversion().major >= 10:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            user32.GetParent.argtypes = [wintypes.HWND]
            user32.GetParent.restype = wintypes.HWND
            handle = user32.GetParent(self.winfo_id()) or self.winfo_id()
            dark = ctypes.c_int(ctk.get_appearance_mode() == "Dark")
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(handle), 20, ctypes.byref(dark), ctypes.sizeof(dark)
            )

    def grab_set(self):
        previous = self.grab_current()
        super().grab_set()
        if previous is not None and previous is not self:
            def restore(event):
                if event.widget is self and previous.winfo_exists():
                    current = previous.grab_current()
                    if current in (None, self):
                        # Wait until Tk releases this window’s grab.
                        def restore_grab():
                            if previous.winfo_exists() and previous.grab_current() is None:
                                previous.grab_set()
                        previous.after_idle(restore_grab)
            self.bind("<Destroy>", restore, add="+")


class Label(tk.Label):
    def __init__(self, master, **options):
        options.setdefault("background", color(CREAM))
        options.setdefault("foreground", color(TEXT))
        options.setdefault("font", (font_family(master), 11))
        options.setdefault("justify", "right")
        super().__init__(master, **options)


class Frame(tk.Frame):
    def __init__(self, master, **options):
        options.setdefault("background", color(CREAM))
        super().__init__(master, **options)


class Listbox(tk.Listbox):
    def __init__(self, master, **options):
        super().__init__(master, background=color(WHITE), foreground=color(TEXT),
                         selectbackground=color(FOREST), selectforeground=color(ON_FOREST),
                         highlightbackground=color(LINE), relief="flat", **options)


class Text(tk.Text):
    def __init__(self, master, **options):
        options.setdefault("font", (font_family(master), 11))
        super().__init__(master, background=color(WHITE), foreground=color(TEXT),
                         insertbackground=color(TEXT), highlightbackground=color(LINE),
                         relief="flat", **options)


def pack_scrollable(widget, container):
    """Expose a scrollbar only when rows overflow their viewport."""
    scrollbar = ttk.Scrollbar(container, orient="vertical", command=widget.yview)

    def update(first, last):
        if float(first) <= 0 and float(last) >= 1:
            scrollbar.pack_forget()
        elif not scrollbar.winfo_manager():
            scrollbar.pack(side="left", fill="y", before=widget)
        scrollbar.set(first, last)

    widget.configure(yscrollcommand=update)
    widget.pack(side="right", fill="both", expand=True)


def _prompt(title, message, parent=None, *, question=False, entry=False, show=None, initialvalue=None, destructive=False):
    parent = parent if parent is not None else tk._default_root
    if parent is None:
        # Handles errors before the appearance and main window are initialized.
        from tkinter import messagebox as native
        return native.showerror(title, message)
    window = Window(parent)
    window.title(title)
    window.minsize(340, 140)
    window.resizable(False, False)
    display = persian_display(window)
    frame = ttk.Frame(window, padding=20)
    frame.pack(fill="both", expand=True)
    label = ttk.Label(frame, text=display(message), wraplength=min(540, window.winfo_screenwidth() - 130),
                      justify="right", anchor="e")
    label.pack(fill="x", pady=(0, 16))
    result = None if entry else False

    def accept():
        nonlocal result
        result = field.get() if entry else True
        window.destroy()

    if entry:
        field = ttk.Entry(frame, justify="right", show=show or "")
        if initialvalue is not None:
            field.insert(0, initialvalue)
            field.selection_range(0, "end")
        field.pack(fill="x", pady=(0, 14))
    actions = ttk.Frame(frame)
    actions.pack(fill="x")
    if question or entry:
        cancel = ttk.Button(actions, text=display("انصراف") if entry else display("خیر"),
                            command=window.destroy)
        cancel.pack(side="left", padx=(0, 8))
    button = ttk.Button(actions, text=display("بله") if question else display("تأیید"),
                        style="Danger.TButton" if destructive else "Primary.TButton", command=accept)
    button.pack(side="right")
    window.bind("<Escape>", lambda _event: window.destroy())
    if not question:
        window.bind("<Return>", lambda _event: accept())
    window.grab_set()
    if entry:
        field.focus_set()
    elif question:
        cancel.focus_set()
    else:
        button.focus_set()
    window.wait_window()
    return result


class messagebox:
    @staticmethod
    def askyesno(title, message, parent=None, icon=None):
        return _prompt(title, message, parent, question=True, destructive=icon == "warning")

    @staticmethod
    def showerror(title, message, parent=None):
        _prompt(title, message, parent, destructive=True)

    @staticmethod
    def showinfo(title, message, parent=None):
        _prompt(title, message, parent)

    showwarning = showinfo


class simpledialog:
    @staticmethod
    def askstring(title, prompt, parent=None, show=None, initialvalue=None):
        return _prompt(title, prompt, parent, entry=True, show=show, initialvalue=initialvalue)
