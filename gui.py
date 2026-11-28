import sqlite3
import os
import sys
import subprocess
import webbrowser

import qrcode
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from database import (
    get_product,
    get_open_cashier_session,
    open_cashier_session,
    close_cashier_session,
    get_session_orders,
    get_session_refund_total,
    get_session_refunds_by_method,
    save_order,
    get_cafe_tables,
    get_table_bill_details,
    open_table_bill,
    close_table_bill,
    get_order_items,
    get_table_bill_items,
    cancel_empty_table_bill,
    calculate_discount,
    get_direct_sale_receipt,
    get_table_receipt,
    get_cafe_settings,
    initialize_database,
)

from product_management import ProductManagement
from sales_report import SalesReport
from receipt import show_receipt_preview, format_receipt
from database import get_direct_sale_receipt
from cafe_settings import show_cafe_settings
from table_management import show_table_management
from database import backup_database
from menu_export import export_menu_json
from menu_sync import MenuSync


class CafePOS:
    def __init__(self, root):
        self.root = root
        self.root.title("صندوق فروش کافه")
        self.root.geometry("1050x680")
        self.root.minsize(850, 550)

        self.products = []
        self.cart = []

        self.selected_table_id = None
        self.selected_table_name = None
        self.selected_bill_id = None

        self.menu_status = tk.StringVar(root)
        self.menu_sync = MenuSync()
        self.root.bind("<Destroy>", self.stop_menu_sync, add="+")
        self.setup_style()
        self.build_interface()
        self.update_status()
        self.load_products()
        self.refresh_menu_status()

    def setup_style(self):
        self.root.configure(bg="#f4f5f7")

        style = ttk.Style()
        style.configure(
            "TButton",
            font=("Tahoma", 11),
            padding=8
        )
        style.configure(
            "TLabel",
            font=("Tahoma", 11)
        )

    def build_interface(self):
        # Header
        header = tk.Frame(
            self.root,
            bg="#172554",
            height=90
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        self.header_title = tk.Label(
            header,
            text="",
            bg="#172554",
            fg="white",
            font=("Tahoma", 20, "bold")
        )
        self.header_title.pack(side="right", padx=25, pady=20)

        self.refresh_cafe_name()

        self.status_label = tk.Label(
            header,
            bg="#172554",
            fg="#bbf7d0",
            font=("Tahoma", 11)
        )
        self.status_label.pack(
            side="left", padx=25, pady=25
        )

        # Cashier controls
        controls = tk.Frame(
            self.root,
            bg="#f4f5f7"
        )
        controls.pack(fill="x", padx=20, pady=15)

        self.table_status_label = tk.Label(
            controls,
            text="نوع فروش: مستقیم",
            bg="#f4f5f7",
            fg="#172554",
            font=("Tahoma", 11, "bold")
        )

        self.table_status_label.pack(side="left", padx=10)
        management_row = ttk.Frame(self.root)
        management_row.pack(fill="x", padx=20, pady=(0, 5))

        ttk.Button(
            controls,
            text="باز کردن صندوق",
            command=self.open_cashier
        ).pack(side="right", padx=5)

        ttk.Button(
            controls,
            text="بستن صندوق",
            command=self.close_cashier
        ).pack(side="right", padx=5)

        ttk.Button(
            controls,
            text="مدیریت محصولات",
            command=self.open_product_management
        ).pack(side="right", padx=5)
        
        
        ttk.Button(
            controls,
            text="منوی آنلاین",
            command=self.show_online_menu
        ).pack(side="right", padx=5)

        ttk.Button(
            controls,
            text="گزارش فروش",
            command=self.open_sales_report
        ).pack(side="right", padx=5)


        ttk.Button(
            controls,
            text="تنظیمات کافه",
            command=lambda: (
                show_cafe_settings(self.root),
                self.refresh_cafe_name()
            )
        ).pack(side="right", padx=5)


        ttk.Button(
            controls,
            text="میزها",
            command=self.open_tables_window
        ).pack(side="right", padx=5)

        
        ttk.Button(
            management_row,
            text="مدیریت میزها",
            command=lambda: show_table_management(self.root),
            width=18
        ).pack(side="right", padx=5)
        
        
        ttk.Button(
            management_row,
            text="پشتیبان‌گیری",
            command=self.backup_data,
            width=18
        ).pack(side="right", padx=5)
        
        
        ttk.Button(
            management_row,
            text="بازیابی اطلاعات",
            command=self.restore_data,
            width=18
        ).pack(side="right", padx=5)
        
        ttk.Button(
            controls,
            text="فروش مستقیم",
            command=self.select_direct_sale
        ).pack(side="right", padx=5)


        # Main content
        content = tk.Frame(
            self.root,
            bg="#f4f5f7"
        )
        content.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=10
        )

        # Products on the right
        products_panel = tk.LabelFrame(
            content,
            text="محصولات",
            font=("Tahoma", 13, "bold"),
            bg="white",
            padx=15,
            pady=15
        )
        products_panel.pack(
            side="right",
            fill="both",
            expand=True,
            padx=8
        )

        self.products_frame = tk.Frame(
            products_panel,
            bg="white"
        )
        self.products_frame.pack(
            fill="both",
            expand=True
        )

        # Cart on the left
        cart_panel = tk.LabelFrame(
            content,
            text="سبد خرید",
            font=("Tahoma", 13, "bold"),
            bg="white",
            padx=15,
            pady=15
        )
        cart_panel.pack(
            side="left",
            fill="both",
            expand=True,
            padx=8
        )

        self.cart_list = tk.Listbox(
            cart_panel,
            font=("Tahoma", 12),
            height=14
        )
        if "justify" in self.cart_list.keys():
            self.cart_list.configure(justify="right")
        self.cart_list.pack(
            fill="both",
            expand=True,
            pady=10
        )

        ttk.Button(
            cart_panel,
            text="حذف محصول انتخاب‌شده",
            command=self.remove_from_cart
        ).pack(fill="x", pady=5)

        self.total_label = tk.Label(
            cart_panel,
            text="مبلغ کل: ۰ تومان",
            bg="white",
            fg="#172554",
            font=("Tahoma", 15, "bold")
        )
        self.total_label.pack(pady=15)

        tk.Button(
            cart_panel,
            text="ثبت سفارش",
            command=self.checkout,
            bg="#15803d",
            fg="white",
            activebackground="#166534",
            activeforeground="white",
            font=("Tahoma", 13, "bold"),
            relief="flat",
            pady=12
        ).pack(fill="x")


    def refresh_cafe_name(self):
        settings = get_cafe_settings()

        self.header_title.config(
            text=f'{settings["cafe_name"]} | صندوق فروش'
        )


    def update_status(self):
        session_id = get_open_cashier_session()

        if session_id is None:
            self.status_label.config(
                text="صندوق بسته است",
                fg="#fecaca"
            )
        else:
            self.status_label.config(
                text=f"صندوق باز است | شیفت {session_id}",
                fg="#bbf7d0"
            )

    def load_products(self):
        self.products = get_product()

        for widget in self.products_frame.winfo_children():
            widget.destroy()

        for index, product in enumerate(self.products):
            product_id, name, price = product

            button = tk.Button(
                self.products_frame,
                text=f"{name}\n{price:,} تومان",
                font=("Tahoma", 12),
                bg="#e2e8f0",
                fg="#172554",
                relief="flat",
                height=3,
                command=lambda p=product: self.add_to_cart(p)
            )

            row = index // 3
            column = 2 - (index % 3)

            button.grid(
                row=row,
                column=column,
                padx=6,
                pady=6,
                sticky="nsew"
            )

        for column in range(3):
            self.products_frame.grid_columnconfigure(
                column,
                weight=1
            )

    def add_to_cart(self, product):
        if get_open_cashier_session() is None:
            messagebox.showwarning(
                "صندوق",
                "ابتدا صندوق را باز کنید."
            )
            return

        product_id, name, price = product

        # Increase quantity if product is already in cart.
        for item in self.cart:
            if item["product_id"] == product_id:
                item["quantity"] += 1
                self.refresh_cart()
                return

        self.cart.append({
            "product_id": product_id,
            "name": name,
            "price": price,
            "quantity": 1
        })

        self.refresh_cart()

    def refresh_cart(self):
        self.cart_list.delete(0, tk.END)

        total = 0

        for item in self.cart:
            item_total = item["price"] * item["quantity"]
            total += item_total

            self.cart_list.insert(
                tk.END,
                f'{item["name"]} × {item["quantity"]}'
                f'  |  {item_total:,} تومان'
            )

        self.total_label.config(
            text=f"مبلغ کل: {total:,} تومان"
        )

    def remove_from_cart(self):
        selected = self.cart_list.curselection()

        if not selected:
            messagebox.showwarning(
                "سبد خرید",
                "ابتدا یک محصول انتخاب کنید."
            )
            return

        self.cart.pop(selected[0])
        self.refresh_cart()


    def ask_payment_details(self, subtotal, parent=None):
        if parent is None:
            parent = self.root

        window = tk.Toplevel(parent)
        window.title("پرداخت و تخفیف")
        window.geometry("390x420")
        window.transient(parent)
        window.grab_set()
        window.resizable(False, False)

        payment_method = tk.StringVar(value="card")
        discount_type = tk.StringVar(value="none")
        discount_value = tk.StringVar(value="0")

        result = {"value": None}

        tk.Label(
            window,
            text=f"مبلغ اولیه: {subtotal:,} تومان",
            font=("Tahoma", 13, "bold")
        ).pack(pady=12)

        tk.Label(
            window,
            text="نوع تخفیف:",
            font=("Tahoma", 11)
        ).pack()

        discount_options = ttk.Combobox(
            window,
            state="readonly",
            values=["بدون تخفیف", "درصدی", "مبلغ ثابت"],
            justify="right"
        )
        discount_options.current(0)
        discount_options.pack(pady=6)

        tk.Label(
            window,
            text="مقدار تخفیف:",
            font=("Tahoma", 11)
        ).pack()

        discount_entry = ttk.Entry(
            window,
            textvariable=discount_value,
            justify="center"
        )
        discount_entry.pack(pady=6)

        final_label = tk.Label(
            window,
            text=f"مبلغ قابل پرداخت: {subtotal:,} تومان",
            font=("Tahoma", 12, "bold"),
            fg="#15803d"
        )
        final_label.pack(pady=10)

        tk.Label(
            window,
            text="روش پرداخت:",
            font=("Tahoma", 11)
        ).pack()

        tk.Radiobutton(
            window,
            text="کارت",
            variable=payment_method,
            value="card"
        ).pack()

        tk.Radiobutton(
            window,
            text="نقدی",
            variable=payment_method,
            value="cash"
        ).pack()

        def get_discount():
            selected = discount_options.get()

            types = {
                "بدون تخفیف": "none",
                "درصدی": "percent",
                "مبلغ ثابت": "amount"
            }

            selected_type = types[selected]

            if selected_type == "none":
                value = 0
            else:
                raw_value = discount_value.get().strip()

                if not raw_value.isdecimal():
                    raise ValueError(
                        "مقدار تخفیف باید یک عدد صحیح غیرمنفی باشد."
                    )

                value = int(raw_value)

            amount, final_total = calculate_discount(
                subtotal,
                selected_type,
                value
            )

            return selected_type, value, amount, final_total

        def update_total(*args):
            try:
                _, _, amount, final_total = get_discount()

                final_label.config(
                    text=(
                        f"تخفیف: {amount:,} تومان\n"
                        f"مبلغ قابل پرداخت: {final_total:,} تومان"
                    ),
                    fg="#15803d"
                )
            except ValueError:
                final_label.config(
                    text="مقدار تخفیف نامعتبر است",
                    fg="#dc2626"
                )

        def confirm():
            try:
                selected_type, value, amount, final_total = get_discount()
            except ValueError as error:
                messagebox.showerror(
                    "خطای تخفیف",
                    str(error),
                    parent=window
                )
                return

            result["value"] = {
                "payment_method": payment_method.get(),
                "discount_type": selected_type,
                "discount_value": value,
                "discount_amount": amount,
                "final_total": final_total
            }

            window.destroy()

        discount_options.bind(
            "<<ComboboxSelected>>",
            update_total
        )
        discount_value.trace_add("write", update_total)

        ttk.Button(
            window,
            text="تأیید پرداخت",
            command=confirm
        ).pack(fill="x", padx=35, pady=12)

        parent.wait_window(window)

        return result["value"]


    def checkout(self):
        session_id = get_open_cashier_session()

        if session_id is None:
            messagebox.showwarning(
                "صندوق",
                "ابتدا صندوق را باز کنید."
            )
            return

        if not self.cart:
            messagebox.showwarning(
                "سبد خرید",
                "سبد خرید خالی است."
            )
            return

        subtotal = sum(
            item["price"] * item["quantity"]
            for item in self.cart
        )

        is_direct_sale = self.selected_bill_id is None

        if is_direct_sale:
            payment = self.ask_payment_details(subtotal)

            if payment is None:
                return

            total = payment["final_total"]
            payment_method = payment["payment_method"]
            discount_type = payment["discount_type"]
            discount_value = payment["discount_value"]

            confirmation_text = (
                "نوع فروش: فروش مستقیم\n"
                f"مبلغ اولیه: {subtotal:,} تومان\n"
                f"تخفیف: {payment['discount_amount']:,} تومان\n"
                f"مبلغ قابل پرداخت: {total:,} تومان\n\n"
                "آیا پرداخت انجام شد و سفارش ثبت شود؟"
            )
        else:
            # Table orders are not paid until the bill is closed.
            total = subtotal
            payment_method = None
            discount_type = "none"
            discount_value = 0

            confirmation_text = (
                f"میز: {self.selected_table_name}\n"
                f"مبلغ سفارش: {total:,} تومان\n\n"
                "آیا سفارش به صورتحساب میز اضافه شود؟"
            )

        confirmed = messagebox.askyesno(
            "تأیید سفارش",
            confirmation_text
        )

        if not confirmed:
            return

        try:
            order_id = save_order(
                session_id,
                total,
                self.cart,
                bill_id=self.selected_bill_id,
                payment_method=payment_method,
                discount_type=discount_type,
                discount_value=discount_value
            )
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"سفارش ثبت نشد:\n{error}"
            )
            return

        self.cart.clear()
        self.refresh_cart()

        if not is_direct_sale:
            table_name = self.selected_table_name

            self.selected_table_id = None
            self.selected_table_name = None
            self.selected_bill_id = None

            self.table_status_label.config(
                text="نوع فروش: مستقیم"
            )

            messagebox.showinfo(
                "ثبت موفق",
                f"سفارش {table_name} با موفقیت ثبت شد.\n"
                f"مبلغ سفارش: {total:,} تومان\n\n"
                "نوع فروش به فروش مستقیم تغییر کرد."
            )
        else:
            messagebox.showinfo(
                "ثبت موفق",
                "سفارش با موفقیت ثبت شد.\n"
                f"مبلغ اولیه: {subtotal:,} تومان\n"
                f"تخفیف: {payment['discount_amount']:,} تومان\n"
                f"مبلغ پرداخت‌شده: {total:,} تومان"
            )

            try:
                receipt_data = get_direct_sale_receipt(order_id)
                receipt_text = format_receipt(receipt_data)

                show_receipt_preview(
                    self.root,
                    receipt_text,
                    receipt_data=receipt_data
                )

            except Exception as error:
                messagebox.showerror(
                    "خطای رسید",
                    f"فروش ثبت شد، اما رسید نمایش داده نشد:\n{error}"
                )

    def open_cashier(self):
        if get_open_cashier_session() is not None:
            messagebox.showwarning(
                "صندوق",
                "صندوق از قبل باز است."
            )
            return

        open_cashier_session()
        self.update_status()


    def close_cashier(self):
        session_id = get_open_cashier_session()

        if session_id is None:
            messagebox.showwarning(
                "صندوق",
                "هیچ صندوق بازی وجود ندارد."
            )
            return

        if self.cart:
            messagebox.showwarning(
                "سبد خرید",
                "ابتدا سفارش فعلی را ثبت یا حذف کنید."
            )
            return

        try:
            sales = get_session_orders(session_id)
            total = sum(sale[3] for sale in sales)

            refund_total = get_session_refund_total(session_id)
            net_total = total - refund_total

            tables = get_cafe_tables()

        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"محاسبه گزارش شیفت ناموفق بود:\n{error}"
            )
            return

        # Find tables with unpaid bills.
        open_tables = [
            table_name
            for table_id, table_name, open_bill_id in tables
            if open_bill_id is not None
        ]

        # Simple shift-closing summary.
        message = (
            f"شماره شیفت: {session_id}\n"
            f"تعداد فروش‌ها: {len(sales)}\n"
            "────────────────────\n"
            f"فروش پس از تخفیف: {total:,} تومان\n"
            f"مجموع بازپرداخت‌ها: {refund_total:,} تومان\n"
            "────────────────────\n"
            f"فروش خالص: {net_total:,} تومان"
        )

        # Warn about unpaid table bills.
        if open_tables:
            table_names = "، ".join(open_tables)

            message += (
                f"\n\n⚠ صورتحساب باز: {len(open_tables)}"
                f"\nمیزها: {table_names}"
                "\nاین صورتحساب‌ها به شیفت بعد منتقل می‌شوند."
            )

        message += "\n\nآیا صندوق بسته شود؟"

        confirmed = messagebox.askyesno(
            "گزارش پایان شیفت",
            message
        )

        if not confirmed:
            return

        try:
            close_cashier_session()
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"بستن صندوق ناموفق بود:\n{error}"
            )
            return

        self.update_status()


    def open_product_management(self):
        ProductManagement(
            self.root,
            on_close=self.load_products
    )
     
        
    def stop_menu_sync(self, event):
        if event.widget is self.root:
            self.menu_sync.stop()

    def refresh_menu_status(self):
        self.menu_status.set(self.menu_sync.get_status())
        self.root.after(1000, self.refresh_menu_status)

    def show_online_menu(self):
        window = tk.Toplevel(self.root)
        window.title("منوی آنلاین")
        window.transient(self.root)
        ttk.Label(window, textvariable=self.menu_status).pack(padx=20, pady=12)

        if self.menu_sync.url:
            address = ttk.Entry(window, width=65)
            address.insert(0, self.menu_sync.url)
            address.config(state="readonly")
            address.pack(padx=20, pady=6)
            ttk.Button(window, text="باز کردن منو",
                       command=lambda: webbrowser.open(self.menu_sync.url)).pack(pady=4)
            ttk.Button(window, text="ذخیره کد QR",
                       command=lambda: self.save_menu_qr(window)).pack(pady=4)
            ttk.Button(window, text="تنظیم توکن GitHub",
                       command=lambda: self.set_menu_token(window)).pack(pady=4)

        ttk.Button(window, text="خروجی فایل منو", command=self.export_digital_menu).pack(
            padx=20, pady=12
        )

    def set_menu_token(self, window):
        token = simpledialog.askstring(
            "حساب انتشار منو", "توکن Fine-grained GitHub", show="*", parent=window
        )
        if not token:
            return
        try:
            self.menu_sync.save_token(token)
        except ValueError as error:
            messagebox.showerror("توکن نامعتبر", str(error), parent=window)
        except Exception:
            messagebox.showerror(
                "ذخیره رمز ناموفق بود",
                "دسترسی به مدیریت اعتبارنامه ویندوز ممکن نیست.",
                parent=window,
            )

    def save_menu_qr(self, window):
        path = filedialog.asksaveasfilename(
            parent=window, initialfile="Cafe-Masir-QR.png", defaultextension=".png",
            filetypes=[("PNG image", "*.png")],
        )
        if not path:
            return
        try:
            qrcode.make(self.menu_sync.url, box_size=14, border=4).save(path)
        except Exception as error:
            messagebox.showerror("خطا در ذخیره کد QR", str(error), parent=window)

    def export_digital_menu(self):
        try:
            output_path = export_menu_json()

            messagebox.showinfo(
                "منوی دیجیتال",
                f"فایل منوی دیجیتال با موفقیت ساخته شد:\n{output_path}",
                parent=self.root
            )

        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"ساخت فایل منوی دیجیتال ناموفق بود:\n{error}",
                parent=self.root
            )        


    def open_sales_report(self):
        SalesReport(self.root)



    def open_bill_details(self, table_id, table_name, bill_id, tables_window):
        bill = get_table_bill_details(bill_id)

        bill_window = tk.Toplevel(self.root)
        bill_window.title(f"صورتحساب {table_name}")
        bill_window.geometry("550x550")

        tk.Label(
            bill_window,
            text=f"صورتحساب {table_name}",
            font=("Tahoma", 18, "bold")
        ).pack(pady=15)

        orders_frame = tk.Frame(bill_window)
        orders_frame.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=10
        )

        items = get_table_bill_items(bill_id)

        for product_name, quantity, price in items:
            item_total = quantity * price

            tk.Label(
                orders_frame,
                text=(
                    f"{product_name} × {quantity}"
                    f"   |   {item_total:,} تومان"
                ),
                font=("Tahoma", 12),
                anchor="e"
            ).pack(
                fill="x",
                pady=5
            )

        tk.Label(
            bill_window,
            text=f"مبلغ کل: {bill['total']:,} تومان",
            font=("Tahoma", 15, "bold")
        ).pack(pady=15)

        ttk.Button(
            bill_window,
            text="انتخاب میز و افزودن سفارش",
            command=lambda: self.select_table_from_bill(
                table_id,
                table_name,
                bill_id,
                bill_window,
                tables_window
            )
        ).pack(
            fill="x",
            padx=20,
            pady=5
        )

        ttk.Button(
            bill_window,
            text="پرداخت و بستن صورتحساب",
            command=lambda: self.pay_bill_from_window(
                bill_id,
                bill_window,
                tables_window
            )
        ).pack(
            fill="x",
            padx=20,
            pady=5
        )


        if not bill["orders"]:
            ttk.Button(
                bill_window,
                text="لغو صورتحساب خالی",
                command=lambda: self.cancel_empty_bill_from_window(
                    bill_id,
                    bill_window,
                    tables_window
                )
            ).pack(
                fill="x",
                padx=20,
                pady=5
            )
    
    
    def cancel_empty_bill_from_window(
        self,
        bill_id,
        bill_window,
        tables_window
    ):
        confirmed = messagebox.askyesno(
            "لغو صورتحساب",
            "این صورتحساب خالی است.\n"
            "آیا صورتحساب لغو و میز آزاد شود؟",
            parent=bill_window
        )

        if not confirmed:
            return

        try:
            cancel_empty_table_bill(bill_id)
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"لغو صورتحساب ناموفق بود:\n{error}",
                parent=bill_window
            )
            return

        # If this bill is currently selected on the POS,
        # return the POS to direct-sale mode.
        if self.selected_bill_id == bill_id:
            self.selected_table_id = None
            self.selected_table_name = None
            self.selected_bill_id = None

            self.table_status_label.config(
                text="نوع فروش: مستقیم"
            )

        bill_window.destroy()
        tables_window.destroy()

        messagebox.showinfo(
            "لغو صورتحساب",
            "صورتحساب خالی لغو شد و میز آزاد شد."
        )
            

    def pay_bill_from_window(
            self,
            bill_id,
            bill_window,
            tables_window
        ):
        try:
            bill = get_table_bill_details(bill_id)
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"دریافت صورتحساب ناموفق بود:\n{error}",
                parent=bill_window
            )
            return

        if bill["status"] != "open":
            messagebox.showwarning(
                "پرداخت",
                "این صورتحساب قبلاً بسته شده است.",
                parent=bill_window
            )
            return

        subtotal = bill["total"]

        if subtotal <= 0:
            messagebox.showwarning(
                "پرداخت",
                "صورتحساب این میز خالی است.",
                parent=bill_window
            )
            return

        session_id = get_open_cashier_session()

        if session_id is None:
            messagebox.showwarning(
                "پرداخت",
                "برای ثبت پرداخت ابتدا صندوق را باز کنید.",
                parent=bill_window
            )
            return

        payment = self.ask_payment_details(
            subtotal,
            parent=bill_window
        )

        if payment is None:
            return

        confirmed = messagebox.askyesno(
            "تأیید پرداخت",
            f"میز: {bill['table_name']}\n"
            f"مبلغ اولیه: {subtotal:,} تومان\n"
            f"تخفیف: {payment['discount_amount']:,} تومان\n"
            f"مبلغ قابل پرداخت: {payment['final_total']:,} تومان\n\n"
            "آیا پرداخت انجام شد؟",
            parent=bill_window
        )

        if not confirmed:
            return

        try:
            final_total = close_table_bill(
                bill_id,
                session_id,
                payment["payment_method"],
                discount_type=payment["discount_type"],
                discount_value=payment["discount_value"]
            )
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"بستن صورتحساب ناموفق بود:\n{error}",
                parent=bill_window
            )
            return

        if self.selected_bill_id == bill_id:
            self.selected_table_id = None
            self.selected_table_name = None
            self.selected_bill_id = None

            self.table_status_label.config(
                text="نوع فروش: مستقیم"
            )

        table_name = bill["table_name"]

        bill_window.destroy()
        tables_window.destroy()

        messagebox.showinfo(
            "پرداخت موفق",
            f"صورتحساب {table_name} بسته شد.\n"
            f"مبلغ اولیه: {subtotal:,} تومان\n"
            f"تخفیف: {payment['discount_amount']:,} تومان\n"
            f"مبلغ پرداخت‌شده: {final_total:,} تومان"
        )

        try:
            receipt_data = get_table_receipt(bill_id)
            receipt_text = format_receipt(receipt_data)

            show_receipt_preview(
                self.root,
                receipt_text,
                receipt_data=receipt_data
            )

        except Exception as error:
            messagebox.showerror(
                "خطای رسید",
                f"پرداخت ثبت شد، اما رسید نمایش داده نشد:\n{error}"
            )


    def select_table_from_bill(
        self,
        table_id,
        table_name,
        bill_id,
        bill_window,
        tables_window
    ):
        # Select the existing open bill.
        self.selected_table_id = table_id
        self.selected_table_name = table_name
        self.selected_bill_id = bill_id

        # Update the main POS screen.
        self.table_status_label.config(
            text=f"نوع فروش: میز | {table_name}"
        )

        # Close both table-related windows.
        bill_window.destroy()
        tables_window.destroy()


    def select_table(self, table_id, table_name, bill_id, window):
        # If the table is free, start a new bill for this customer group.
        if bill_id is None:
            try:
                bill_id = open_table_bill(table_id)
            except Exception as error:
                messagebox.showerror(
                    "خطا",
                    f"صورتحساب میز باز نشد:\n{error}",
                    parent=window
                )
                return

        self.selected_table_id = table_id
        self.selected_table_name = table_name
        self.selected_bill_id = bill_id

        self.table_status_label.config(
            text=f"نوع فروش: میز | {table_name}"
        )

        window.destroy()



    def select_direct_sale(self):
        if self.cart:
            messagebox.showwarning(
                "سبد خرید",
                "ابتدا سفارش فعلی را ثبت یا حذف کنید."
            )
            return

        self.selected_table_id = None
        self.selected_table_name = None
        self.selected_bill_id = None

        self.table_status_label.config(
            text="نوع فروش: مستقیم"
        )


    def open_tables_window(self):
        window = tk.Toplevel(self.root)
        window.title("مدیریت میزها")
        window.geometry("500x500")

        title = tk.Label(
            window,
            text="میزهای کافه",
            font=("Tahoma", 18, "bold")
        )
        title.pack(pady=15)

        tables_frame = tk.Frame(window)
        tables_frame.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=10
        )

        tables = get_cafe_tables()

        for table_id, table_name, open_bill_id in tables:

            if open_bill_id is None:
                status_text = "آزاد"

                button_command = lambda tid=table_id, tname=table_name: (
                    self.select_table(
                        tid,
                        tname,
                        None,
                        window
                    )
                )

            else:
                bill = get_table_bill_details(open_bill_id)
                total = bill["total"]

                if not bill["orders"]:
                    status_text = "صورتحساب خالی"

                else:
                    status_text = (
                        f"در حال استفاده\n"
                        f"{total:,} تومان"
                    )

                button_command = lambda tid=table_id, tname=table_name, bid=open_bill_id: (
                    self.open_bill_details(
                        tid,
                        tname,
                        bid,
                        window
                    )
                )

            table_button = tk.Button(
                tables_frame,
                text=f"{table_name}\n{status_text}",
                font=("Tahoma", 14),
                width=18,
                height=4,
                command=button_command
            )

            table_button.pack(pady=8)
 
            
    def backup_data(self):
        destination = filedialog.asksaveasfilename(
            parent=self.root,
            title="ذخیره نسخه پشتیبان",
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db")],
            initialfile="CafePOS_Backup.db"
        )

        if not destination:
            return

        try:
            backup_database(destination)

            messagebox.showinfo(
                "پشتیبان‌گیری",
                "نسخه پشتیبان با موفقیت ذخیره شد.",
                parent=self.root
            )

        except Exception as error:
            messagebox.showerror(
                "خطای پشتیبان‌گیری",
                str(error),
                parent=self.root
            )


    def restore_data(self):
        # Prevent restoring during an active cashier session.
        if get_open_cashier_session() is not None:
            messagebox.showwarning(
                "بازیابی اطلاعات",
                "ابتدا صندوق را ببندید.",
                parent=self.root
            )
            return

        # Prevent losing an unfinished order.
        if self.cart:
            messagebox.showwarning(
                "بازیابی اطلاعات",
                "ابتدا سبد خرید را خالی کنید.",
                parent=self.root
            )
            return

        # Ask the user to select a backup file.
        backup_path = filedialog.askopenfilename(
            parent=self.root,
            title="انتخاب فایل پشتیبان",
            filetypes=[("SQLite Database", "*.db")]
        )

        if not backup_path:
            return

        # Locate the Restore worker.
        if getattr(sys, "frozen", False):
            app_folder = Path(sys.executable).resolve().parent
            worker_path = app_folder / "CafePOSRestore.exe"
        else:
            app_folder = Path(__file__).resolve().parent
            worker_path = app_folder / "restore_worker.py"

        if not worker_path.is_file():
            messagebox.showerror(
                "خطای بازیابی",
                "برنامه بازیابی اطلاعات پیدا نشد.",
                parent=self.root
            )
            return

        confirmed = messagebox.askyesno(
            "تأیید بازیابی اطلاعات",
            "آیا مطمئن هستید؟\n\n"
            "اطلاعات فعلی صندوق با اطلاعات فایل پشتیبان جایگزین می‌شود.\n\n"
            f"فایل انتخاب‌شده:\n{backup_path}\n\n"
            "برای ادامه، گزینه بله را انتخاب کنید.",
            parent=self.root,
            icon="warning"
        )

        if not confirmed:
            return

        from database import get_database_path

        database_path = Path(get_database_path()).resolve()

        if getattr(sys, "frozen", False):
            command = [
                str(worker_path),
                str(backup_path),
                str(database_path),
                str(os.getpid())
            ]
        else:
            command = [
                sys.executable,
                str(worker_path),
                str(backup_path),
                str(database_path),
                str(os.getpid())
            ]

        try:
            subprocess.Popen(
                command,
                cwd=str(app_folder)
            )
        except Exception as error:
            messagebox.showerror(
                "خطای بازیابی",
                f"برنامه بازیابی اجرا نشد:\n{error}",
                parent=self.root
            )
            return

        self.root.destroy()
        

if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    try:
        initialize_database()
    except (OSError, ValueError, sqlite3.Error) as error:
        messagebox.showerror(
            "ارتقای پایگاه داده ناموفق بود",
            f"صندوق باز نشد. پرونده‌ها را بررسی کنید.\n{error}",
            parent=root,
        )
        root.destroy()
        raise SystemExit(1)
    root.deiconify()
    app = CafePOS(root)
    root.mainloop()
