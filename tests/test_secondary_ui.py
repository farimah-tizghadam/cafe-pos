"""Render the production widgets against a disposable till in both themes."""
from contextlib import ExitStack, closing
import csv
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform == "win32" or os.environ.get("DISPLAY"), "Requires a Tk desktop")
class SecondaryWindowTests(unittest.TestCase):
    def test_secondary_windows_in_both_themes(self):
        import customtkinter as ctk
        import tkinter as tk
        from PIL import ImageGrab
        from tkinter import ttk

        if sys.platform != "win32":
            from types import SimpleNamespace
            sys.modules.setdefault("win32print", SimpleNamespace())

        import database as db
        import gui
        import menu_sync
        import printer
        import ui_theme
        from date_picker import pick_date
        from website_editor import WebsiteEditor
        from receipt import format_receipt, show_receipt_preview
        from sales_report import SalesReport
        from ui_assets import register_vazirmatn
        from ui_palette import CREAM
        from ui_theme import Window, apply_theme, load_theme, simpledialog

        output = os.environ.get("CAFEPOS_UI_SCREENSHOTS")
        with TemporaryDirectory() as folder, ExitStack() as patches:
            data = Path(folder)
            for module in (db, menu_sync, ui_theme):
                patches.enter_context(patch.object(module, "get_database_path", return_value=data / "cafe.db"))
            db.initialize_database()
            db.add_products("قهوه", 150000, "قهوه گرم")
            db.add_cafe_table("میز یک")
            db.open_cashier_session()
            session = db.get_open_cashier_session()
            items = [{"product_id": 1, "quantity": 1, "price": 150000}]
            sale = db.save_order(session, 150000, items, payment_method="cash")
            db.refund_direct_sale(sale, "نمونه", "cash")
            with closing(db.connect()) as conn, conn:
                conn.execute("UPDATE orders SET created_at='2025-03-20 23:59:59' WHERE id=?", (sale,))
                conn.execute("UPDATE refunds SET refunded_at='2025-03-21 01:02:03' WHERE order_id=?", (sale,))
            bill = db.open_table_bill(1)
            db.save_order(session, 150000, items, bill_id=bill)
            receipt = db.get_direct_sale_receipt(sale)
            self.assertIn("۱۴۰۳/۱۲/۳۰ ۲۳:۵۹:۵۹", format_receipt(receipt))
            register_vazirmatn()
            root = ctk.CTk()
            self.addCleanup(root.destroy)
            callback_errors = []
            root.report_callback_exception = lambda *error: callback_errors.append(error[1])
            app = gui.CafePOS(root)
            root.update()
            self.assertIsNone(app.menu_sync.url)

            def latest():
                return [widget for widget in root.winfo_children() if isinstance(widget, Window)][-1]

            def record(name, window):
                window.lift()
                root.update()
                self.assertTrue(window.winfo_viewable(), name)
                self.assertGreater(window.winfo_width(), 200, name)
                self.assertLess(window.winfo_height(), root.winfo_screenheight(), name)
                self.assertEqual(window.cget("background"), ui_theme.color(CREAM), name)
                if output:
                    folder = Path(output)
                    folder.mkdir(parents=True, exist_ok=True)
                    window.attributes("-topmost", True)
                    root.update()
                    root.after(90)  # Allow the compositor to present the lifted window.
                    x, y = window.winfo_rootx(), window.winfo_rooty()
                    ImageGrab.grab(bbox=(x, y, x + window.winfo_width(), y + window.winfo_height())).save(
                        folder / f"{mode.lower()}-{name}.png"
                    )
                    window.attributes("-topmost", False)

            def modal(name, action):
                captured = []

                def visit():
                    window = latest()
                    try:
                        record(name, window)
                        captured.append(True)
                    finally:
                        window.destroy()

                root.after(100, visit)
                action()
                self.assertEqual(captured, [True], name)

            for mode in ("Light", "Dark"):
                with self.subTest(theme=mode):
                    apply_theme(root, mode, persist=True)
                    self.assertEqual(load_theme(), mode)
                    for name, action in (
                        ("products", app.open_product_management),
                        ("table-settings", app.open_table_management),
                        ("tables", app.open_tables_window),
                        ("settings", app.open_cafe_settings),
                        ("online", app.show_online_menu),
                    ):
                        action()
                        window = latest()
                        record(name, window)
                        if name == "products":
                            self.assertTrue(window.new_price_entry.winfo_viewable())
                            buttons = [child for frame in window.winfo_children() for child in frame.winfo_children()
                                       if isinstance(child, ttk.Button)]
                            for button in buttons:
                                self.assertTrue(button.winfo_viewable(), button.cget("text"))
                        window.destroy()
                    manager = app.open_category_management()
                    if mode == "Light":
                        manager.name.insert(0, "پیتزا")
                        manager.description.insert("1.0", "پیتزای تازه")
                        manager.save()
                        self.assertIn("پیتزا", app.screen.categories)
                    record("categories", manager)
                    manager.destroy()
                    app.open_product_management()
                    products = latest()
                    self.assertIn("پیتزا", products.category_combo["values"])
                    if mode == "Light":
                        products.name_entry.insert(0, "پیتزا سبزیجات")
                        products.price_entry.insert(0, "250000")
                        products.category_combo.set("پیتزا")
                        with patch("product_management.messagebox.showinfo") as success:
                            products.add_product()
                            success.assert_called_once()
                        self.assertIn("پیتزا سبزیجات", products.product_list.get(0, "end")[-1])
                    products.close_window()
                    root.update()
                    self.assertIn("پیتزا", app.screen.category_buttons)
                    self.assertTrue(any(row[1] == "پیتزا سبزیجات" and row[3] == "پیتزا"
                                        for row in app.screen.catalog))
                    app.show_online_menu()
                    online = latest()
                    editor = WebsiteEditor(online)
                    record("website-editor", editor)
                    editor.fields["name"].delete(0, "end")
                    editor.fields["name"].insert(0, f"نمونه {mode}")
                    editor.preview()
                    preview = next(child for child in editor.winfo_children() if isinstance(child, Window))
                    record("website-local-preview", preview)
                    preview.destroy()
                    root.update()
                    with patch("website_editor.messagebox.askyesno", return_value=False) as confirm:
                        editor.cancel()
                        confirm.assert_called_once()
                        self.assertTrue(editor.winfo_exists())
                    editor.save()
                    editor = WebsiteEditor(online)
                    self.assertEqual(editor.fields["name"].get(), f"نمونه {mode}")
                    editor.destroy()
                    online.destroy()
                    app.open_tables_window()
                    table_list = latest()
                    app.open_bill_details(1, "میز یک", bill, table_list)
                    bill_window = next(widget for widget in table_list.winfo_children() if isinstance(widget, Window))
                    record("table-order", bill_window)
                    bill_window.destroy()
                    table_list.destroy()

                    report = SalesReport(root)
                    for entry in (report.start_date_entry, report.end_date_entry):
                        entry.delete(0, "end")
                        entry.insert(0, "۱۴۰۳/۱۲/۳۰")
                    report.show_date_report()
                    children = report.orders_table.get_children()
                    self.assertEqual(children, (f"order:{sale}",))
                    report.orders_table.selection_set(children[0])
                    report.show_order_items()
                    self.assertIn("۱۴۰۴/۰۱/۰۱", report.refund_date_label.cget("text"))
                    record("reports", report)
                    self.assertTrue(report.report_total_label.winfo_viewable())
                    item = report.details_table.get_children()[0]
                    _, y, _, height = report.details_table.bbox(item)
                    self.assertLessEqual(y + height, report.details_table.winfo_height())
                    csv_path = data / "sales.csv"
                    with patch("sales_report.filedialog.asksaveasfilename", return_value=str(csv_path)):
                        # Inspect report output without blocking on the success notification.
                        with patch("sales_report.messagebox.showinfo"):
                            report.export_csv()
                    with csv_path.open(encoding="utf-8-sig", newline="") as file:
                        rows = list(csv.reader(file))
                    self.assertEqual(rows[1][1], "۱۴۰۳/۱۲/۳۰ ۲۳:۵۹:۵۹")
                    self.assertEqual(rows[1][-1], "۱۴۰۴/۰۱/۰۱ ۰۱:۰۲:۰۳")
                    pick_date(report, report.start_date_entry)
                    picker = next(widget for widget in report.winfo_children() if isinstance(widget, Window))
                    record("calendar", picker)
                    picker.destroy()
                    root.update()
                    self.assertIs(report.grab_current(), report)
                    report.destroy()

                    show_receipt_preview(root, format_receipt(receipt), receipt)
                    window = latest()
                    record("receipt", window)
                    window.destroy()

                    modal("payment", lambda: app.ask_payment_details(150000))
                    modal("cashier-close", app.close_cashier)
                    self.assertEqual(db.get_open_cashier_session(), session)
                    modal("refund-reason", lambda: simpledialog.askstring("دلیل بازپرداخت", "دلیل را وارد کنید.", parent=root))
                    modal("error", lambda: ui_theme.messagebox.showerror("خطا", "ذخیره انجام نشد.", parent=root))
                    modal("restore-confirmation", lambda: ui_theme.messagebox.askyesno(
                        "تأیید بازیابی اطلاعات", "آیا اطلاعات از نسخهٔ پشتیبان بازیابی شود؟", parent=root, icon="warning"))
                    with patch.object(printer, "get_installed_printers", return_value=["Test printer"]), patch.object(
                        printer, "get_default_printer", return_value=None
                    ):
                        modal("printer", lambda: printer.show_printer_selection(root))
                    backup = data / f"backup-{mode}.db"
                    with patch("gui.filedialog.asksaveasfilename", return_value=str(backup)):
                        modal("backup", app.backup_data)
                    self.assertTrue(backup.is_file())

            self.assertFalse(callback_errors)
            self.assertEqual(load_theme(), "Dark")
