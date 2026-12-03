"""Persian desktop category manager."""
from sqlite3 import Error as DatabaseError
from tkinter import ttk

from categories import (category_product_count, delete_category, list_categories,
                        move_category, save_category, set_category_active)
from ui_assets import persian_digits, persian_display
from ui_theme import Text, Window, messagebox, pack_scrollable


class CategoryManagement(Window):
    def __init__(self, parent, changed):
        super().__init__(parent)
        self.title("مدیریت دسته‌بندی‌ها")
        self.geometry("760x580")
        self.minsize(630, 510)
        self.grab_set()
        self.changed = changed
        self.display = persian_display(self)
        self.rows = {}

        controls = ttk.Frame(self, padding=12)
        controls.pack(side="bottom", fill="x")
        for text, command, style in (
            ("دستهٔ جدید", self.new, "TButton"), ("ذخیره", self.save, "Primary.TButton"),
            ("بالا", lambda: self.move(-1), "TButton"), ("پایین", lambda: self.move(1), "TButton"),
            ("فعال / غیرفعال", self.toggle, "TButton"), ("حذف", self.remove, "Danger.TButton"),
        ):
            ttk.Button(controls, text=self.display(text), command=command, style=style).pack(side="right", padx=3)

        editor = ttk.Frame(self, padding=(12, 4))
        editor.pack(side="bottom", fill="x")
        ttk.Label(editor, text=self.display("نام دسته‌بندی"), anchor="e").pack(fill="x")
        self.name = ttk.Entry(editor, justify="right")
        self.name.pack(fill="x", pady=(2, 6))
        ttk.Label(editor, text=self.display("توضیحات عمومی در سایت"), anchor="e").pack(fill="x")
        self.description = Text(editor, height=3, wrap="word", padx=6, pady=4)
        self.description.tag_configure("rtl", justify="right")
        self.description.pack(fill="x", pady=(2, 4))

        ttk.Label(self, text=self.display("غیرفعال کردن، دسته را در فروش و منوی آنلاین پنهان می‌کند."),
                  anchor="e").pack(fill="x", padx=12, pady=8)
        table = ttk.Frame(self, padding=(12, 0))
        table.pack(fill="both", expand=True)
        self.list = ttk.Treeview(table, columns=("status", "name", "order"), show="headings", selectmode="browse")
        for column, title, width in (("order", "ترتیب", 70), ("name", "دسته‌بندی", 290), ("status", "وضعیت", 110)):
            self.list.heading(column, text=self.display(title), anchor="e")
            self.list.column(column, width=width, stretch=column == "name", anchor="e")
        pack_scrollable(self.list, table)
        self.list.bind("<<TreeviewSelect>>", self.load_selected)
        self.refresh()

    def selected(self):
        return next((int(item) for item in self.list.selection()), None)

    def fill(self, name="", description=""):
        self.name.delete(0, "end")
        self.name.insert(0, name)
        self.description.delete("1.0", "end")
        self.description.insert("1.0", description, "rtl")

    def load_selected(self, _event=None):
        row = self.rows.get(self.selected())
        if row:
            self.fill(row[1], row[2])

    def refresh(self, selected=None):
        self.rows = {row[0]: row for row in list_categories()}
        self.list.delete(*self.list.get_children())
        for index, (category, name, _, _, active) in enumerate(self.rows.values(), 1):
            self.list.insert("", "end", iid=str(category), values=(
                self.display("فعال" if active else "غیرفعال"), self.display(name), persian_digits(index)))
        if selected in self.rows:
            self.list.selection_set(str(selected))
            self.list.see(str(selected))
            self.load_selected()
        else:
            self.fill()

    def new(self):
        selection = self.list.selection()
        if selection:
            self.list.selection_remove(*selection)
        self.fill()
        self.name.focus_set()

    def apply(self, operation):
        try:
            selected = operation()
            self.refresh(selected)
            self.changed()
        except (ValueError, OSError, DatabaseError) as error:
            messagebox.showerror("تغییر دسته‌بندی انجام نشد", str(error), parent=self)

    def save(self):
        self.apply(lambda: save_category(self.name.get(), self.description.get("1.0", "end-1c"), self.selected()))

    def move(self, offset):
        selected = self.selected()
        if selected is not None:
            def move():
                move_category(selected, offset)
                return selected
            self.apply(move)

    def toggle(self):
        selected = self.selected()
        if selected is not None:
            def toggle():
                set_category_active(selected, not self.rows[selected][4])
                return selected
            self.apply(toggle)

    def remove(self):
        selected = self.selected()
        if selected is None:
            return
        count = category_product_count(selected)
        if not count:
            if messagebox.askyesno("حذف دسته‌بندی", "دسته‌بندی بدون محصول حذف شود؟",
                                   parent=self, icon="warning"):
                self.apply(lambda: delete_category(selected))
            return
        options = {name: key for key, name, _, _, active in list_categories() if active and key != selected}
        if not options:
            messagebox.showwarning("دستهٔ جایگزین", "ابتدا یک دسته‌بندی فعال دیگر ایجاد کنید.", parent=self)
            return
        dialog = Window(self)
        dialog.title("انتقال محصولات و حذف دسته‌بندی")
        dialog.grab_set()
        contents = ttk.Frame(dialog, padding=16)
        contents.pack(fill="both", expand=True)
        ttk.Label(contents, text=self.display(f"دستهٔ جایگزین برای {persian_digits(count)} محصول را انتخاب کنید.")
                  ).pack(pady=5)
        entry = ttk.Combobox(contents, values=list(options), state="readonly", justify="right")
        entry.pack(fill="x", pady=6)
        def confirm():
            target = options.get(entry.get())
            if target is not None and messagebox.askyesno(
                "تأیید انتقال", "همهٔ محصولات منتقل و دستهٔ قبلی حذف شود؟", parent=dialog, icon="warning"
            ):
                dialog.destroy()
                self.apply(lambda: delete_category(selected, target))
        ttk.Button(contents, text=self.display("انتقال و حذف"), style="Danger.TButton", command=confirm).pack(pady=6)
        ttk.Button(contents, text=self.display("انصراف"), command=dialog.destroy).pack()
