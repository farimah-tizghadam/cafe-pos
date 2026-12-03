"""Offline editor for information that will be publicly visible on the café website."""
from io import BytesIO
from tkinter import filedialog, ttk

import customtkinter as ctk
from PIL import Image, ImageTk

from categories import list_categories
from category_management import CategoryManagement
from ui_assets import persian_display
from ui_palette import CREAM
from ui_theme import Text, Window, messagebox
from website_content import (ASSETS, IMAGE_FIELDS, MULTILINE, SECTIONS, load_content,
                             original_content, prepare_website_image, save_content, validate_content)


class WebsiteEditor(Window):
    def __init__(self, parent, changed=lambda: None):
        super().__init__(parent)
        self.title("ویرایش محتوای منوی آنلاین")
        self.geometry("850x650")
        self.minsize(630, 520)
        self.transient(parent)
        self.grab_set()
        self.display = persian_display(self)
        self.fields, self.thumbnails = {}, {}
        settings, self.images = load_content()
        self.defaults = original_content()
        self.original = (settings if settings is not None else self.defaults, self.images.copy())

        actions = ttk.Frame(self, padding=12)
        actions.pack(side="bottom", fill="x")
        for text, command, style in (
            ("ذخیره تغییرات", self.save, "Primary.TButton"),
            ("پیش‌نمایش محلی", self.preview, "TButton"),
            ("بازگردانی محتوای اولیه", self.reset, "Danger.TButton"),
            ("انصراف", self.cancel, "TButton"),
        ):
            ttk.Button(actions, text=self.display(text), command=command, style=style).pack(side="right", padx=4)
        ttk.Label(self, text=self.display("این اطلاعات پس از همگام‌سازی در سایت عمومی دیده می‌شوند."),
                  anchor="e").pack(fill="x", padx=18, pady=10)
        notebook = ttk.Notebook(self)
        notebook.enable_traversal()
        notebook.pack(fill="both", expand=True, padx=14)

        for title, fields in SECTIONS:
            tab = self.new_tab(notebook, title)
            for row, (key, label) in enumerate(fields.items()):
                ttk.Label(tab, text=self.display(label), anchor="e").grid(
                    row=row * 2, column=0, sticky="ew", padx=10, pady=(8, 2))
                if key in MULTILINE:
                    entry = Text(tab, height=3, wrap="word", padx=6, pady=4)
                    entry.tag_configure("rtl", justify="right")
                else:
                    entry = ttk.Entry(tab, justify="right")
                entry.grid(row=row * 2 + 1, column=0, sticky="ew", padx=10, pady=(0, 3))
                self.fields[key] = entry
        categories = self.new_tab(notebook, "بخش‌های منو")
        category_list = ttk.Frame(categories)
        category_list.pack(fill="x", pady=8)
        def refresh_categories():
            for child in category_list.winfo_children():
                child.destroy()
            for title in self.category_summary():
                ttk.Label(category_list, text=self.display(title), anchor="e", justify="right",
                          wraplength=560).pack(fill="x", padx=10, pady=4)
        def update_categories():
            refresh_categories()
            changed()
        ttk.Button(categories, text=self.display("مدیریت دسته‌بندی‌ها"),
                   command=lambda: CategoryManagement(self, update_categories)).pack(anchor="e", padx=10)
        refresh_categories()
        tab = self.new_tab(notebook, "تصاویر")
        for row, (slot, title) in enumerate(IMAGE_FIELDS.items()):
            ttk.Label(tab, text=self.display(title)).grid(row=row, column=2, padx=12)
            image = ttk.Label(tab)
            image.grid(row=row, column=1, padx=15, pady=10)
            self.thumbnails[slot] = image
            controls = ttk.Frame(tab)
            controls.grid(row=row, column=0, padx=10, sticky="e")
            ttk.Button(controls, text=self.display("انتخاب تصویر"), command=lambda key=slot: self.choose(key)).pack(fill="x")
            ttk.Button(controls, text=self.display("تصویر اولیه"), command=lambda key=slot: self.reset_image(key)).pack(fill="x")
            self.update_thumbnail(slot)
        self.fill({**self.defaults, **self.original[0]})
        self.original = (self.snapshot(), self.images.copy())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _event: self.cancel())

    def category_summary(self):
        return [f"{name} · {'فعال' if active else 'غیرفعال'}\n{description}"
                for _, name, description, _, active in list_categories()]

    def new_tab(self, notebook, title):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=self.display(title))
        tab = ctk.CTkScrollableFrame(frame, fg_color=CREAM, corner_radius=0)
        tab.pack(fill="both", expand=True)
        tab.columnconfigure(0, weight=1)
        return tab

    def fill(self, settings):
        for key, entry in self.fields.items():
            value = settings.get(key, "")
            if isinstance(entry, Text):
                entry.delete("1.0", "end")
                entry.insert("1.0", value, "rtl")
            else:
                entry.delete(0, "end")
                entry.insert(0, value)

    def snapshot(self):
        return {key: entry.get("1.0", "end-1c") if isinstance(entry, Text) else entry.get()
                for key, entry in self.fields.items()}

    def update_thumbnail(self, slot):
        photo = self.preview_image(slot, (145, 90))
        label = self.thumbnails[slot]
        label.configure(image=photo)
        label.image = photo

    def preview_image(self, slot, size):
        source = BytesIO(self.images[slot]) if slot in self.images else ASSETS / f"{slot}.webp"
        with Image.open(source) as image:
            preview = image.copy()
        preview.thumbnail(size)
        return ImageTk.PhotoImage(preview, master=self)

    def choose(self, slot):
        path = filedialog.askopenfilename(parent=self, filetypes=[("JPG, PNG, WebP", "*.jpg *.jpeg *.png *.webp")])
        if path:
            try:
                self.images[slot] = prepare_website_image(path, slot)
                self.update_thumbnail(slot)
            except (OSError, ValueError, Image.DecompressionBombError) as error:
                messagebox.showerror("تصویر نامعتبر", str(error), parent=self)

    def reset_image(self, slot):
        self.images.pop(slot, None)
        self.update_thumbnail(slot)

    def reset(self):
        if messagebox.askyesno("بازگردانی محتوا", "متن و تصاویر اولیه جایگزین شوند؟",
                               parent=self, icon="warning"):
            self.fill(self.defaults)
            for slot in IMAGE_FIELDS:
                self.reset_image(slot)

    def cancel(self):
        if (self.snapshot(), self.images) == self.original or messagebox.askyesno(
            "تغییرات ذخیره نشده", "بدون ذخیره خارج شوید؟", parent=self, icon="warning"
        ):
            self.destroy()

    def save(self):
        try:
            save_content(self.snapshot(), self.images)
        except (OSError, ValueError) as error:
            messagebox.showerror("ذخیره انجام نشد", str(error), parent=self)
            return
        except Exception as error:
            messagebox.showerror("خطای پایگاه داده", str(error), parent=self)
            return
        self.destroy()

    def preview(self):
        try:
            settings = validate_content(self.snapshot())
        except ValueError as error:
            messagebox.showerror("محتوای نامعتبر", str(error), parent=self)
            return
        window = Window(self)
        window.title("پیش‌نمایش محلی محتوا")
        window.geometry("700x590")
        window.grab_set()
        view = ctk.CTkScrollableFrame(window, fg_color=CREAM)
        view.pack(fill="both", expand=True, padx=10, pady=10)
        photos = ttk.Frame(view)
        photos.pack(fill="x")
        for slot in IMAGE_FIELDS:
            photo = self.preview_image(slot, (100, 75))
            label = ttk.Label(photos, image=photo)
            label.image = photo
            label.pack(side="right", padx=4)
        for title, fields in SECTIONS:
            group = ttk.LabelFrame(view, text=self.display(title), padding=8)
            group.pack(fill="x", pady=6)
            for key, label in fields.items():
                if settings.get(key):
                    ttk.Label(group, text=self.display(f"{label}\n{settings[key]}"), wraplength=570,
                              justify="right", anchor="e").pack(fill="x", pady=3)
        group = ttk.LabelFrame(view, text=self.display("بخش‌های منو"), padding=8)
        group.pack(fill="x", pady=6)
        for title in self.category_summary():
            ttk.Label(group, text=self.display(title), wraplength=570, justify="right", anchor="e"
                      ).pack(fill="x", pady=3)
        ttk.Button(window, text=self.display("بستن"), command=window.destroy).pack(pady=5)
