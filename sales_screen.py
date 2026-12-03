"""CustomTkinter view for CafePOS's main sales screen."""
from contextlib import closing
from functools import lru_cache
from io import BytesIO
import unicodedata

import customtkinter as ctk
import tkinter as tk
from PIL import Image, ImageOps

from database import connect, get_database_path
from ui_assets import font_family, icon_image, load_cafe_logo, money, persian_digits, persian_display

from ui_palette import CREAM, WHITE, SOFT, TEXT, MUTED, LINE, FOREST, ON_FOREST, FOREST_HOVER, DANGER, ICON
from ui_theme import apply_theme

CHIPS = [
    (("#EFE3D8", "#48382E"), ("#674C3B", "#EDD6C5")),
    (("#E7ECDB", "#364530"), ("#3F572E", "#D5E7BE")),
    (("#E2EDF2", "#2A404C"), ("#355969", "#C8E4F1")),
    (("#F2E8D4", "#483F29"), ("#68572B", "#F4E1A9")),
    (("#F2E3E6", "#4B3339"), ("#744854", "#F0CBD3")),
    (("#ECE6F3", "#433952"), ("#5C4578", "#E6D7F6")),
]
PAGE_SIZE = 18


def search_key(value):
    return " ".join("".join(
        letter for letter in unicodedata.normalize("NFKC", value.casefold())
        .translate(str.maketrans("يىكأإآٱ", "ییکاااا")).replace("\u200c", " ")
        if unicodedata.category(letter) != "Mn"
    ).split())


def read_photo(product_id):
    with closing(connect()) as connection:
        row = connection.execute(
            "SELECT jpeg FROM product_photos WHERE product_id = ?", (product_id,)
        ).fetchone()
    if row:
        try:
            with Image.open(BytesIO(row[0])) as source:
                if source.width * source.height <= 25_000_000:
                    source.thumbnail((704, 384), Image.Resampling.LANCZOS)
                    return source.convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    return None


class SalesScreen:
    def __init__(self, root, controller):
        self.root = root
        self.controller = controller
        self.display = persian_display(root)
        self.family = font_family(root)
        self.search = tk.StringVar(root)
        self.catalog = []
        self.categories = []
        self.category = None
        self.limit = PAGE_SIZE
        self.grid_layout = None
        self.pending_render = None
        self.icons = {}
        self.photo = lru_cache(maxsize=42)(read_photo)
        self.actions = {}
        self.product_buttons = {}
        self.cart_buttons = {}

        root.configure(fg_color=CREAM)
        self.shell = ctk.CTkFrame(root, fg_color=CREAM, corner_radius=0)
        self.shell.pack(fill="both", expand=True)
        self.shell.grid_rowconfigure(0, weight=1)
        self.shell.grid_columnconfigure(1, weight=1, minsize=360)
        self.build_sidebar()
        self.build_catalog()
        self.build_cart()
        self.search.trace_add("write", self.search_changed)

    def font(self, size, bold=False):
        return (self.family, size, "bold" if bold else "normal")

    def label(self, parent, text="", size=14, color=TEXT, bold=False, **kwargs):
        return ctk.CTkLabel(parent, text=self.display(text), font=self.font(size, bold),
                            text_color=color, **kwargs)

    def icon(self, name, colors=ICON, size=18):
        key = (name, colors, size)
        if key not in self.icons:
            self.icons[key] = ctk.CTkImage(icon_image(name, colors[0]), icon_image(name, colors[1]),
                                           size=(size, size))
        return self.icons[key]

    def button(self, parent, text, command, *, icon=None, fg=SOFT, color=TEXT,
               hover=LINE, height=42, width=48, size=13, **kwargs):
        return ctk.CTkButton(
            parent, text=self.display(text), command=command, height=height, width=width,
            font=self.font(size, True), fg_color=fg, text_color=color, hover_color=hover,
            corner_radius=10, image=icon, compound="right", **kwargs,
        )

    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self.shell, fg_color=WHITE, corner_radius=0, width=178)
        sidebar.grid(row=0, column=2, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(1, weight=1)
        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=13, pady=(21, 14))
        logo = load_cafe_logo(get_database_path())
        badge = ctk.CTkLabel(
            brand, text="", image=ctk.CTkImage(logo, size=(36, 36)) if logo else self.icon("cup", ON_FOREST, 23),
            fg_color=SOFT if logo else FOREST, width=38, height=38, corner_radius=11,
        )
        badge.pack(side="right")
        titles = ctk.CTkFrame(brand, fg_color="transparent")
        titles.pack(side="right", padx=(2, 8), fill="x", expand=True)
        self.label(titles, "CafePOS", size=17, bold=True, anchor="e", height=23).pack(fill="x")
        self.brand_name = self.label(titles, size=12, anchor="e", color=MUTED,
                                     height=20, wraplength=105, justify="right")
        self.brand_name.pack(fill="x")

        nav = ctk.CTkScrollableFrame(sidebar, fg_color=WHITE, corner_radius=0, width=157)
        nav.grid(row=1, column=0, sticky="nsew", padx=(5, 3))
        for title, entries in (
            ("فروش", (
                ("direct", "فروش مستقیم", "cart", self.controller.select_direct_sale),
                ("tables", "میزها", "tables", self.controller.open_tables_window),
                ("register-open", "باز کردن صندوق", "register", self.controller.open_cashier),
                ("register-close", "بستن صندوق", "register", self.controller.close_cashier),
            )),
            ("مدیریت", (
                ("products", "مدیریت محصولات", "products", self.controller.open_product_management),
                ("categories", "مدیریت دسته‌بندی‌ها", "products", self.controller.open_category_management),
                ("table-settings", "مدیریت میزها", "tables", self.controller.open_table_management),
                ("reports", "گزارش فروش", "report", self.controller.open_sales_report),
                ("online", "منوی آنلاین", "globe", self.controller.show_online_menu),
                ("settings", "تنظیمات کافه", "settings", self.controller.open_cafe_settings),
                ("backup", "پشتیبان‌گیری", "backup", self.controller.backup_data),
                ("restore", "بازیابی اطلاعات", "restore", self.controller.restore_data),
            )),
        ):
            self.label(nav, title, size=11, color=MUTED, anchor="e").pack(fill="x", padx=10, pady=(9, 1))
            for key, label, icon, callback in entries:
                button = self.button(nav, label, callback, icon=self.icon(icon, size=16),
                                     fg=SOFT if key == "direct" else "transparent",
                                     hover=SOFT, anchor="e", height=38, size=12)
                button.pack(fill="x", padx=3, pady=2)
                self.actions[key] = button

        self.theme_button = self.button(sidebar, ("حالت روشن" if ctk.get_appearance_mode() == "Dark" else "حالت تیره"), self.toggle_theme,
                                        icon=self.icon("theme", size=17))
        self.theme_button.grid(row=2, column=0, padx=12, pady=12, sticky="ew")

    def build_catalog(self):
        panel = ctk.CTkFrame(self.shell, fg_color=CREAM, corner_radius=0)
        panel.grid(row=0, column=1, sticky="nsew", padx=(18, 16), pady=(17, 12))
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(3, weight=1)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.label(top, "صندوق فروش", size=27, bold=True).pack(side="right", anchor="n")
        states = ctk.CTkFrame(top, fg_color="transparent")
        states.pack(side="left", anchor="n")
        self.cash_status = self.label(states, size=12, bold=True, anchor="e")
        self.cash_status.pack(anchor="e")
        self.sync_status = self.label(states, size=11, color=MUTED, anchor="e", justify="right",
                                      wraplength=205)
        self.sync_status.pack(anchor="e", pady=(0, 1))

        search_box = ctk.CTkFrame(panel, fg_color=WHITE, border_width=1, border_color=LINE,
                                  height=45, corner_radius=12)
        search_box.grid(row=1, column=0, sticky="ew")
        search_box.pack_propagate(False)
        self.label(search_box, image=self.icon("search", size=18)).pack(side="right", padx=11)
        self.search_entry = ctk.CTkEntry(
            search_box, textvariable=self.search, justify="right", font=self.font(14),
            fg_color=WHITE, text_color=TEXT, border_width=0, height=38,
        )
        self.search_entry.pack(side="right", fill="x", expand=True, padx=(2, 0), pady=3)
        # CustomTkinter suppresses placeholders when the entry has a textvariable.
        self.search_hint = self.label(search_box, "جست‌وجوی محصول", size=12, color=MUTED)
        self.search_hint.pack(side="right", before=self.search_entry, padx=(0, 7))
        self.search_hint.bind("<Button-1>", lambda _event: self.search_entry.focus_set())

        self.filters = ctk.CTkScrollableFrame(panel, fg_color="transparent", orientation="horizontal", height=49)
        self.filters.grid(row=2, column=0, sticky="ew", pady=(11, 4))
        self.products_panel = ctk.CTkScrollableFrame(
            panel, fg_color=CREAM, corner_radius=0, scrollbar_button_color=LINE,
            scrollbar_button_hover_color=MUTED, height=120,
        )
        self.products_panel.grid(row=3, column=0, sticky="nsew")
        self.products_panel.bind("<Configure>", self.resized, add="+")
        self.loaded_count = self.label(panel, size=11, color=MUTED, anchor="e")
        self.loaded_count.grid(row=4, column=0, sticky="ew", pady=(4, 0))

    def build_cart(self):
        panel = ctk.CTkFrame(self.shell, fg_color=WHITE, corner_radius=17, width=292,
                             border_width=1, border_color=LINE)
        panel.grid(row=0, column=0, sticky="nsew", padx=(15, 0), pady=15)
        panel.grid_propagate(False)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(2, weight=1)

        title = ctk.CTkFrame(panel, fg_color="transparent")
        title.grid(row=0, column=0, sticky="ew", padx=15, pady=(16, 4))
        self.label(title, "سبد خرید", size=22, bold=True, image=self.icon("cart", size=21),
                   compound="right").pack(side="right")
        self.cart_count = self.label(title, size=12, color=MUTED)
        self.cart_count.pack(side="left")

        self.sale_mode = self.label(panel, "نوع فروش: مستقیم", size=12, color=MUTED, anchor="e",
                                    wraplength=250, justify="right")
        self.sale_mode.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        self.cart_rows = ctk.CTkScrollableFrame(panel, fg_color=WHITE, corner_radius=0, width=260,
                                                height=100, scrollbar_button_color=LINE)
        self.cart_rows.grid(row=2, column=0, sticky="nsew", padx=(8, 8))

        bottom = ctk.CTkFrame(panel, fg_color=SOFT, corner_radius=12)
        bottom.grid(row=3, column=0, sticky="ew", padx=12, pady=12)
        total_area = ctk.CTkFrame(bottom, fg_color="transparent")
        total_area.pack(fill="x", padx=12, pady=(9, 5))
        self.label(total_area, "مبلغ کل", size=13, bold=True).pack(side="right")
        self.total = self.label(total_area, size=17, bold=True)
        self.total.pack(side="left")
        self.checkout_button = self.button(
            bottom, "ثبت سفارش", self.controller.checkout, fg=FOREST, color=ON_FOREST,
            hover=FOREST_HOVER, height=50, size=16,
        )
        self.checkout_button.pack(fill="x", padx=9, pady=(1, 9))

    def set_cafe_name(self, name):
        self.brand_name.configure(text=self.display(name))

    def set_cash_status(self, session):
        text = "صندوق بسته است" if session is None else f"صندوق باز است · نوبت کاری {persian_digits(session)}"
        self.cash_status.configure(text=self.display(text), text_color=DANGER if session is None else TEXT)

    def set_sync_status(self, status):
        self.sync_status.configure(text=self.display(status))

    def set_sale_mode(self, text, table=False):
        self.sale_mode.configure(text=self.display(text))
        self.actions["direct"].configure(fg_color="transparent" if table else SOFT)
        self.actions["tables"].configure(fg_color=SOFT if table else "transparent")
        self.checkout_button.configure(text=self.display("افزودن به میز" if table else "ثبت سفارش"))

    def toggle_theme(self):
        dark = ctk.get_appearance_mode() == "Light"
        apply_theme(self.root, "Dark" if dark else "Light", persist=True)
        self.theme_button.configure(text=self.display("حالت روشن" if dark else "حالت تیره"))

    def set_catalog(self, catalog, categories):
        self.catalog = catalog
        self.categories = categories
        self.photo.cache_clear()
        if self.category not in categories:
            self.category = None
        self.limit = PAGE_SIZE
        self.render_products()

    def search_changed(self, *_args):
        if self.search.get():
            self.search_hint.pack_forget()
        elif not self.search_hint.winfo_manager():
            self.search_hint.pack(side="right", before=self.search_entry, padx=(0, 7))
        self.limit = PAGE_SIZE
        self.schedule_render()

    def resized(self, _event):
        pixels = max(1, self.products_panel.winfo_width())
        if self.layout_for(pixels) != self.grid_layout:
            self.schedule_render()

    def schedule_render(self):
        if self.pending_render is not None:
            self.root.after_cancel(self.pending_render)
        self.pending_render = self.root.after(100, self.render_products)

    def layout_for(self, width):
        columns = max(2, min(5, width // 205))
        card_width = max(126, min(330, (width // columns - 24) // 10 * 10))
        return columns, card_width

    def choose_category(self, category):
        self.category = category
        self.limit = PAGE_SIZE
        self.render_products()

    def render_filters(self):
        canvas = self.filters._parent_canvas
        previous = canvas.xview()[0] if self.category is not None else 1.0
        for child in self.filters.winfo_children():
            child.destroy()
        options = [None, *self.categories]
        self.category_buttons = {}
        for index, category in enumerate(options):
            color, text = CHIPS[index % len(CHIPS)]
            active = category == self.category
            button = self.button(
                self.filters, category or "همه محصولات", lambda c=category: self.choose_category(c),
                fg=FOREST if active else color, color=ON_FOREST if active else text,
                hover=FOREST_HOVER if active else LINE, height=38, width=100, size=12,
            )
            button.pack(side="right", padx=3, pady=3)
            self.category_buttons[category] = button

        # Tk's initial scroll position is the left edge. Start at the right
        # edge so the Persian “all products” control is visible first.
        self.filters.after_idle(lambda: canvas.xview_moveto(previous))

    def show_more(self):
        self.limit += PAGE_SIZE
        self.render_products()

    def render_products(self):
        if self.pending_render is not None:
            self.root.after_cancel(self.pending_render)
            self.pending_render = None
        width = self.products_panel.winfo_width()
        self.grid_layout = self.layout_for(width if width > 1 else 740)
        columns, card_width = self.grid_layout
        self.render_filters()
        for child in self.products_panel.winfo_children():
            child.destroy()
        for column in range(5):
            active = column < columns
            self.products_panel.grid_columnconfigure(column, weight=int(active),
                                                     uniform="cards" if active else "")
        query = search_key(self.search.get())
        products = [
            item for item in self.catalog
            if (self.category is None or item[3] == self.category) and query in search_key(item[1])
        ]
        self.product_buttons = {}
        self.loaded_count.configure(text=self.display(f"{persian_digits(len(products))} محصول"))
        if not products:
            self.label(self.products_panel, "محصولی پیدا نشد", size=16, color=MUTED).grid(
                row=0, column=0, columnspan=columns, sticky="ew", pady=35
            )
            return
        for index, (pid, name, price, category) in enumerate(products[:self.limit]):
            card = ctk.CTkFrame(self.products_panel, fg_color=WHITE, corner_radius=14,
                                border_color=LINE, border_width=1)
            card.grid(row=index // columns, column=columns - index % columns - 1,
                      padx=5, pady=5, sticky="nsew")
            callback = lambda product=(pid, name, price): self.controller.add_to_cart(product)
            bitmap = self.photo(pid)
            if bitmap:
                size = (card_width, 116)
                picture = ImageOps.fit(bitmap, (size[0] * 2, size[1] * 2), Image.Resampling.LANCZOS)
                photo = ctk.CTkImage(picture, size=size)
                media = self.label(card, image=photo, height=116, cursor="hand2")
            else:
                media = self.label(card, image=self.icon("cup", size=37), height=116,
                                   fg_color=SOFT, corner_radius=9)
            media.pack(fill="x", padx=8, pady=(8, 2))
            media.bind("<Button-1>", lambda _event, call=callback: call())
            self.label(card, name, size=15, bold=True, anchor="e", justify="right",
                       wraplength=card_width).pack(fill="x", padx=10, pady=(4, 0))
            details = ctk.CTkFrame(card, fg_color="transparent")
            details.pack(fill="x", padx=9, pady=(2, 8))
            self.label(details, money(price), size=13, bold=True, anchor="e").pack(side="right")
            button = self.button(details, "", callback, icon=self.icon("plus", ON_FOREST, 17),
                                 fg=FOREST, color=ON_FOREST, hover=FOREST_HOVER, width=42, height=40)
            button.pack(side="left")
            self.product_buttons[pid] = button
        if len(products) > self.limit:
            self.button(self.products_panel, "نمایش محصولات بیشتر", self.show_more).grid(
                row=(self.limit + columns - 1) // columns, column=0, columnspan=columns, pady=8
            )

    def render_cart(self, items):
        self.cart_count.configure(text=self.display(f"{persian_digits(sum(item['quantity'] for item in items))} قلم"))
        self.total.configure(text=self.display(money(sum(row["quantity"] * row["price"] for row in items))))
        self.checkout_button.configure(state="normal" if items else "disabled")
        for child in self.cart_rows.winfo_children():
            child.destroy()
        self.cart_buttons = {}
        if not items:
            self.label(self.cart_rows, "سبد خرید خالی است", color=MUTED).pack(fill="x", pady=22)
            return
        for item in items:
            row = ctk.CTkFrame(self.cart_rows, fg_color=CREAM, corner_radius=10)
            row.pack(fill="x", pady=4, padx=(3, 3))
            self.label(row, item["name"], size=14, bold=True, anchor="e", justify="right",
                       wraplength=218).pack(fill="x", padx=10, pady=(5, 0))
            controls = ctk.CTkFrame(row, fg_color="transparent")
            controls.pack(fill="x", padx=7, pady=(2, 7))
            pid = item["product_id"]
            amount = money(item["price"] * item["quantity"])
            self.label(controls, amount, size=11, color=MUTED).pack(side="right")
            for icon, delta in (("trash", None), ("minus", -1), ("plus", 1)):
                if icon == "plus":
                    self.label(controls, persian_digits(item["quantity"]), size=12).pack(side="left", padx=2)
                button = self.button(
                    controls, "", lambda p=pid, d=delta: self.controller.change_cart_quantity(p, d),
                    icon=self.icon(icon, DANGER if delta is None else ICON, size=15),
                    fg=WHITE, width=38, height=40,
                )
                button.pack(side="left", padx=2)
                self.cart_buttons[(pid, icon)] = button
