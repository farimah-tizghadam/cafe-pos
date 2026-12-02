from date_picker import pick_date
from jalali_calendar import format_date, format_timestamp, parse_date
from ui_assets import persian_digits
from ui_assets import font_family
from ui_theme import Window, messagebox, Label, Frame, simpledialog, color, pack_scrollable
from ui_palette import FOREST
import tkinter as tk
from tkinter import ttk, filedialog
import csv

from database import (
    get_open_cashier_session,
    get_current_session_orders,
    get_order_items,
    get_cashier_sessions,
    get_session_orders,
    get_orders_by_date,
    get_table_bill_items,
    get_session_refund_total,
    get_session_refunds_by_method,
    get_refund_total_by_date,
    get_refunds_by_method_and_date,
    refund_direct_sale,
    refund_table_bill,
    get_sale_refund_time,
)

from datetime import date


class SalesReport(Window):

    def __init__(self, parent):
        super().__init__(parent)

        self.title("گزارش فروش")
        self.geometry("980x720")
        self.minsize(750, 550)

        self.transient(parent)
        self.grab_set()

        self.session_options = {}
        self.selected_session_id = None
        self.report_mode = "shift"
        self.refund_dates = {}

        self.build_interface()
        self.refresh_report()
         

    def build_interface(self):
        # Title
        Label(
            self,
            text="گزارش فروش کافه",
            font=(font_family(self), 19, "bold"),
        ).pack(pady=(8, 2))

        self.session_label = Label(
            self,
            text="",
            font=(font_family(self), 11),
        )
        self.session_label.pack()

        self.summary_label = Label(
            self,
            text="",
            font=(font_family(self), 13, "bold"),
            fg=color(FOREST)
        )
        self.summary_label.pack(pady=2)


        # shift selector
        selector_frame = Frame(
            self,
        )
        selector_frame.pack(pady=4)

        Label(
            selector_frame,
            text="انتخاب نوبت کاری:",
            font=(font_family(self), 11),
        ).pack(side="right", padx=8)

        self.session_combo = ttk.Combobox(
            selector_frame,
            state="readonly",
            font=(font_family(self), 11),
            width=78,
            justify="right"
        )
        self.session_combo.pack(side="right")

        self.session_combo.bind(
            "<<ComboboxSelected>>",
            self.on_session_selected
        )

        date_frame = Frame(self)
        date_frame.pack(pady=5)
        for title, attribute in (("از تاریخ", "start_date_entry"), ("تا تاریخ", "end_date_entry")):
            Label(date_frame, text=title).pack(side="right", padx=(12, 4))
            entry = ttk.Entry(date_frame, width=13, justify="center")
            entry.insert(0, format_date(date.today()))
            entry.pack(side="right")
            entry.bind("<Return>", lambda _event: self.show_date_report())
            setattr(self, attribute, entry)
            ttk.Button(date_frame, text="تقویم", command=lambda field=entry: pick_date(self, field)
                       ).pack(side="right", padx=4)
        ttk.Button(date_frame, text="گزارش بازهٔ زمانی", command=self.show_date_report,
                   style="Primary.TButton").pack(side="right", padx=8)

        action_frame = Frame(
            self,
        )
        action_frame.pack(pady=2)

        ttk.Button(action_frame, text="گزارش نوبت کاری", command=self.show_selected_shift
                   ).pack(side="right", padx=5)
        self.refund_button = ttk.Button(
            action_frame,
            text="بازپرداخت فروش",
            command=self.refund_selected_sale,
            style="Danger.TButton",
        )

        self.refund_button.pack(side="right", pady=2)

        ttk.Button(
            action_frame,
            text="به‌روزرسانی گزارش",
            command=self.refresh_report,
        ).pack(side="right", padx=8)

        ttk.Button(
            action_frame,
            text="خروجی اکسل (CSV)",
            command=self.export_csv,
        ).pack(side="right", padx=8)

        summary_frame = ttk.Frame(self, padding=(12, 4))
        summary_frame.pack(side="bottom", fill="x", padx=20)
        self.refund_date_label = ttk.Label(summary_frame, anchor="e")
        self.refund_date_label.pack(fill="x")

        self.report_total_label = Label(
            summary_frame,
            text="مجموع فروش نوبت کاری: ۰ تومان",
            font=(font_family(self), 12, "bold"),
            fg=color(FOREST),
            anchor="e",
        )

        self.report_total_label.pack(fill="x", pady=(2, 0))
        self.report_total_label.bind("<Configure>", lambda event: self.report_total_label.configure(
            wraplength=max(200, event.width - 8)))


        tables = ttk.Frame(self)
        tables.pack(fill="both", expand=True, padx=20)
        tables.columnconfigure(0, weight=1)
        tables.rowconfigure(0, weight=3, uniform="report")
        tables.rowconfigure(1, weight=2, uniform="report")

        orders_frame = ttk.LabelFrame(tables, text="سفارش‌ها", padding=6)
        orders_frame.grid(row=0, column=0, sticky="nsew", pady=3)

        self.orders_table = ttk.Treeview(
            orders_frame,
            columns=("id", "total", "created", "payment_method", "status"),
            displaycolumns=("status", "payment_method", "created", "total", "id"),
            show="headings",
            selectmode="browse",
            height=3
        )

        self.orders_table.heading(
            "id", text="فروش"
        )
        self.orders_table.heading(
            "total", text="مبلغ (تومان)"
        )
        self.orders_table.heading(
            "created", text="زمان ثبت"
        )
        self.orders_table.heading(
            "payment_method", text="روش پرداخت"
        )
        self.orders_table.heading(
            "status", text="وضعیت"
        )

        self.orders_table.column(
            "id", width=120, anchor="center"
        )
        self.orders_table.column(
            "total", width=180, anchor="center"
        )
        self.orders_table.column(
            "created", width=200, anchor="center"
        )
        self.orders_table.column(
            "payment_method", width=110, anchor="center"
        )
        self.orders_table.column(
            "status", width=130, anchor="center"
        )

        pack_scrollable(self.orders_table, orders_frame)

        self.orders_table.bind(
            "<<TreeviewSelect>>",
            self.show_order_items
        )

        details_frame = ttk.LabelFrame(tables, text="جزئیات سفارش انتخاب‌شده", padding=6)
        details_frame.grid(row=1, column=0, sticky="nsew", pady=3)

        details_rows = ttk.Frame(details_frame)
        details_rows.pack(fill="both", expand=True)
        self.details_table = ttk.Treeview(
            details_rows,
            columns=(
                "name",
                "quantity",
                "price",
                "subtotal"
            ),
            displaycolumns=("subtotal", "price", "quantity", "name"),
            show="headings",
            height=2
        )

        for key, title, width in (
            ("name", "نام محصول", 220),
            ("quantity", "تعداد", 90),
            ("price", "قیمت واحد", 150),
            ("subtotal", "مبلغ", 150),
        ):
            self.details_table.heading(
                key, text=title
            )
            self.details_table.column(
                key,
                width=width,
                anchor="center"
            )

        pack_scrollable(self.details_table, details_rows)

    def refresh_shifts(self):
        try:
            sessions = get_cashier_sessions()
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"دریافت نوبت‌های کاری ناموفق بود:\n{error}",
                parent=self
            )
            return

        self.session_options = {}
        labels = []

        for session_id, status, opened_at, closed_at in sessions:
            state = "فعال" if status == 1 else "پایان‌یافته"

            label = (
                f"نوبت کاری {persian_digits(session_id)} · {state}"
                f" | آغاز: {format_timestamp(opened_at)}"
                + (f" | پایان: {format_timestamp(closed_at)}" if closed_at else "")
            )

            labels.append(label)
            self.session_options[label] = session_id

        self.session_combo["values"] = labels

        if not labels:
            self.session_combo.set("")
            self.selected_session_id = None
            self.show_session_orders()
            return

        # Keep the selected shift when refreshing.
        selected_label = next(
            (
                label
                for label, session_id in self.session_options.items()
                if session_id == self.selected_session_id
            ),
            labels[0]
        )

        self.session_combo.set(selected_label)
        self.selected_session_id = self.session_options[selected_label]

        self.show_session_orders()


    def on_session_selected(self, event=None):
        self.report_mode = "shift"
        label = self.session_combo.get()

        self.selected_session_id = self.session_options.get(label)

        self.show_session_orders()


    def show_session_orders(self):
        self.refund_date_label.configure(text="")
        self.refund_dates.clear()
        self.orders_table.delete(
            *self.orders_table.get_children()
        )

        self.details_table.delete(
            *self.details_table.get_children()
        )

        if self.selected_session_id is None:
            self.session_label.config(
                text="هنوز نوبت کاری ثبت نشده است."
            )
            self.summary_label.config(
                text="تعداد فروش‌ها: ۰ | مجموع فروش: ۰ تومان"
            )
            return

        try:
            sales = get_session_orders(
                self.selected_session_id
            )
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"دریافت فروش‌ها ناموفق بود:\n{error}",
                parent=self
            )
            return

        # New database result:
        # sale_type, sale_id, table_name, total, sale_time, payment_method
        total_sales = sum(sale[3] for sale in sales)

        refund_total = get_session_refund_total(
            self.selected_session_id
        )
        net_sales = total_sales - refund_total

        refund_methods = get_session_refunds_by_method(
            self.selected_session_id
        )

        self.show_totals(sales, refund_methods, total_sales, refund_total, net_sales)

        if not sales:
            self.session_label.config(
                text=f"نوبت کاری {self.selected_session_id} - فروشی ثبت نشده است"
            )
        else:
            self.session_label.config(
                text=f"شماره نوبت کاری: {self.selected_session_id}"
            )

        self.summary_label.config(
            text=(
                f"تعداد فروش‌ها: {len(sales)}"
                f" | مجموع فروش: {total_sales:,} تومان"
            )
        )

        for sale_type, sale_id, table_name, total, sale_time, payment_method in sales:

            if payment_method == "cash":
                payment_text = "نقدی"
            elif payment_method == "card":
                payment_text = "کارت"
            else:
                payment_text = "نامشخص"

            if sale_type == "table":
                display_id = f"{table_name} - صورت‌حساب {sale_id}"
                row_id = f"table:{sale_id}"
            else:
                display_id = f"سفارش {sale_id}"
                row_id = f"order:{sale_id}"

            refunded_at = get_sale_refund_time(sale_type, sale_id)
            if refunded_at:
                self.refund_dates[row_id] = format_timestamp(refunded_at)
            status_text = "بازپرداخت‌شده" if refunded_at else "پرداخت‌شده"

            self.orders_table.insert(
                "",
                tk.END,
                iid=row_id,
                values=(
                    display_id,
                    f"{total:,}",
                    format_timestamp(sale_time),
                    payment_text,
                    status_text,
                )
            )


    def show_totals(self, sales, refunds, gross, total_refunds, net):
        methods = {"cash": 0, "card": 0, "unknown": 0}
        for sale in sales:
            method = sale[5]
            methods[method if method in ("cash", "card") else "unknown"] += sale[3]

        def breakdown(title, total, values):
            return persian_digits(
                f"{title}: {total:,} تومان  |  نقدی: {values['cash']:,}  |  "
                f"کارت: {values['card']:,}  |  نامشخص: {values['unknown']:,}"
            )

        self.report_total_label.configure(text="\n".join((
            breakdown("فروش پس از تخفیف", gross, methods),
            breakdown("بازپرداخت", total_refunds, refunds),
            breakdown("فروش خالص", net, {method: value - refunds[method] for method, value in methods.items()}),
        )))

    def show_order_items(self, event=None):
        selected = self.orders_table.selection()
        refund_date = self.refund_dates.get(selected[0]) if selected else None
        self.refund_date_label.configure(text=f"زمان بازپرداخت: {refund_date}" if refund_date else "")

        self.details_table.delete(
            *self.details_table.get_children()
        )

        if not selected:
            return

        row_id = selected[0]

        try:
            sale_type, sale_id_text = row_id.split(":", 1)
            sale_id = int(sale_id_text)

            if sale_type == "table":
                items = get_table_bill_items(sale_id)
            else:
                items = get_order_items(sale_id)

        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"دریافت جزئیات ناموفق بود:\n{error}",
                parent=self
            )
            return

        for name, quantity, price in items:
            self.details_table.insert(
                "",
                tk.END,
                values=(
                    name,
                    quantity,
                    f"{price:,}",
                    f"{quantity * price:,}"
                )
            )  


    def show_date_report(self):
        start_text = self.start_date_entry.get().strip()
        end_text = self.end_date_entry.get().strip()

        try:
            start = parse_date(start_text)
            end = parse_date(end_text)

        except ValueError:
            messagebox.showerror(
                "خطا",
                "تاریخ شمسی را مانند ۱۴۰۵/۰۱/۰۱ وارد کنید.",
                parent=self
            )
            return

        if start > end:
            messagebox.showerror(
                "خطا",
                "تاریخ شروع نباید بعد از تاریخ پایان باشد.",
                parent=self
            )
            return

        try:
            sales = get_orders_by_date(
                start.isoformat(),
                end.isoformat()
            )

        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"دریافت گزارش ناموفق بود:\n{error}",
                parent=self
            )
            return

        self.report_mode = "date"

        self.refund_date_label.configure(text="")
        self.refund_dates.clear()
        self.orders_table.delete(
            *self.orders_table.get_children()
        )

        self.details_table.delete(
            *self.details_table.get_children()
        )

        total_sales = sum(sale[3] for sale in sales)

        refund_total = get_refund_total_by_date(
            start.isoformat(),
            end.isoformat()
        )
        net_sales = total_sales - refund_total

        refund_methods = get_refunds_by_method_and_date(
            start.isoformat(),
            end.isoformat()
        )

        self.show_totals(sales, refund_methods, total_sales, refund_total, net_sales)

        self.session_label.config(
            text=f"گزارش از {format_date(start)} تا {format_date(end)}"
        )

        self.summary_label.config(
            text=(
                f"تعداد فروش‌ها: {len(sales)} | "
                f"مجموع فروش: {total_sales:,} تومان"
            )
        )

        for sale_type, sale_id, table_name, total, sale_time, payment_method in sales:

            if payment_method == "cash":
                payment_text = "نقدی"
            elif payment_method == "card":
                payment_text = "کارت"
            else:
                payment_text = "نامشخص"
            
            if sale_type == "table":
                display_id = f"{table_name} - صورت‌حساب {sale_id}"
                row_id = f"table:{sale_id}"
            else:
                display_id = f"سفارش {sale_id}"
                row_id = f"order:{sale_id}"

            refunded_at = get_sale_refund_time(sale_type, sale_id)
            if refunded_at:
                self.refund_dates[row_id] = format_timestamp(refunded_at)
            status_text = "بازپرداخت‌شده" if refunded_at else "پرداخت‌شده"

            self.orders_table.insert(
                "",
                tk.END,
                iid=row_id,
                values=(
                    display_id,
                    f"{total:,}",
                    format_timestamp(sale_time),
                    payment_text,
                    status_text,
                )
            )
             


    def show_selected_shift(self):
        label = self.session_combo.get()
        session_id = self.session_options.get(label)

        if session_id is None:
            messagebox.showwarning(
                "انتخاب نوبت کاری",
                "لطفاً ابتدا یک نوبت کاری انتخاب کنید.",
                parent=self
            )
            return

        self.selected_session_id = session_id
        self.report_mode = "shift"
        self.show_session_orders()


    def export_csv(self):
        sale_rows = self.orders_table.get_children()

        if not sale_rows:
            messagebox.showinfo(
                "خروجی گزارش",
                "فروشی برای خروجی وجود ندارد.",
                parent=self
            )
            return

        export_rows = []

        try:
            for row_id in sale_rows:
                display_name, formatted_total, sale_time, payment_text, status_text = (
                    self.orders_table.item(row_id, "values")
                )

                sale_total = int(
                    str(formatted_total).replace(",", "")
                )

                sale_type, sale_id_text = row_id.split(":", 1)
                sale_id = int(sale_id_text)

                if sale_type == "table":
                    items = get_table_bill_items(sale_id)
                else:
                    items = get_order_items(sale_id)

                if not items:
                    export_rows.append([
                        display_name,
                        sale_time,
                        payment_text,
                        status_text,
                        "",
                        "",
                        "",
                        "",
                        sale_total,
                        self.refund_dates.get(row_id, ""),
                    ])
                    continue

                for index, (name, quantity, price) in enumerate(items):
                    export_rows.append([
                        display_name,
                        sale_time,
                        payment_text,
                        status_text,
                        name,
                        quantity,
                        price,
                        quantity * price,
                        sale_total if index == 0 else "",
                        self.refund_dates.get(row_id, ""),
                    ])

        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"آماده‌سازی گزارش ناموفق بود:\n{error}",
                parent=self
            )
            return

        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="ذخیره گزارش فروش",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile="sales_report.csv"
        )

        if not file_path:
            return

        try:
            with open(
                file_path,
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as file:
                writer = csv.writer(file)

                writer.writerow([
                    "فروش",
                    "زمان فروش",
                    "روش پرداخت",
                    "وضعیت",
                    "نام محصول",
                    "تعداد",
                    "قیمت واحد (تومان)",
                    "مبلغ ردیف (تومان)",
                    "جمع فروش (تومان)",
                    "زمان بازپرداخت"
                ])

                writer.writerows(export_rows)

        except OSError as error:
            messagebox.showerror(
                "خطا",
                f"ذخیره فایل ناموفق بود:\n{error}",
                parent=self
            )
            return

        messagebox.showinfo(
            "خروجی گزارش",
            "فایل گزارش با موفقیت ذخیره شد.",
            parent=self
        )


    def refund_selected_sale(self):
        selected = self.orders_table.selection()

        if not selected:
            messagebox.showwarning(
                "انتخاب فروش",
                "لطفاً ابتدا یک فروش را انتخاب کنید.",
                parent=self
            )
            return

        # A refund must belong to an open cashier shift.
        try:
            session = get_open_cashier_session()
        except Exception as error:
            messagebox.showerror(
                "خطا",
                f"بررسی وضعیت صندوق ناموفق بود:\n{error}",
                parent=self
            )
            return

        if session is None:
            messagebox.showwarning(
                "صندوق بسته است",
                "برای بازپرداخت، ابتدا صندوق را باز کنید.",
                parent=self
            )
            return

        row_id = selected[0]
        sale_type, sale_id_text = row_id.split(":", 1)
        sale_id = int(sale_id_text)

        values = self.orders_table.item(row_id, "values")
        sale_name = values[0]
        sale_amount = values[1]

        if values[4] == "بازپرداخت‌شده":
            messagebox.showwarning(
                "بازپرداخت تکراری",
                "این فروش قبلاً بازپرداخت شده است.",
                parent=self
            )
            return

        reason = simpledialog.askstring(
            "دلیل بازپرداخت",
            (
                f"فروش: {sale_name}\n"
                f"مبلغ: {sale_amount} تومان\n"
                "دلیل بازپرداخت را وارد کنید:"
            ),
            parent=self
        )

        # Cancel was pressed.
        if reason is None:
            return

        reason = reason.strip()

        if not reason:
            messagebox.showwarning(
                "دلیل بازپرداخت",
                "وارد کردن دلیل بازپرداخت الزامی است.",
                parent=self
            )
            return

        payment_window = Window(self)
        payment_window.title("روش بازپرداخت")
        payment_window.geometry("320x190")
        payment_window.transient(self)
        payment_window.grab_set()

        selected_method = tk.StringVar(value="card")
        method_confirmed = {"value": False}

        Label(
            payment_window,
            text="مبلغ چگونه بازپرداخت می‌شود؟",
            font=(font_family(self), 11)
        ).pack(pady=12)

        ttk.Radiobutton(
            payment_window,
            text="کارت",
            variable=selected_method,
            value="card"
        ).pack()

        ttk.Radiobutton(
            payment_window,
            text="نقدی",
            variable=selected_method,
            value="cash"
        ).pack()

        def confirm_refund_method():
            method_confirmed["value"] = True
            payment_window.destroy()

        ttk.Button(
            payment_window,
            text="تأیید",
            command=confirm_refund_method
        ).pack(pady=12)

        self.wait_window(payment_window)

        if not method_confirmed["value"]:
            return

        payment_method = selected_method.get()

        confirmed = messagebox.askyesno(
            "تأیید بازپرداخت",
            (
                f"آیا از بازپرداخت کامل این فروش مطمئن هستید؟\n\n"
                f"فروش: {sale_name}\n"
                f"مبلغ: {sale_amount} تومان\n"
                f"دلیل: {reason}\n"
                f"روش بازپرداخت: {'نقدی' if payment_method == 'cash' else 'کارت'}\n\n"
                "این عملیات قابل بازگشت نیست."
            ),
            icon="warning",
            parent=self
        )

        if not confirmed:
            return

        try:
            if sale_type == "table":
                refund_table_bill(sale_id, reason, payment_method)
            elif sale_type == "order":
                refund_direct_sale(sale_id, reason, payment_method)
            else:
                raise ValueError("نوع فروش نامعتبر است.")

        except Exception as error:
            messagebox.showerror(
                "خطای بازپرداخت",
                f"ثبت بازپرداخت ناموفق بود:\n{error}",
                parent=self
            )
            return

        self.refresh_report()

        messagebox.showinfo(
            "بازپرداخت موفق",
            "بازپرداخت با موفقیت ثبت شد.",
            parent=self
        )

        
    def refresh_report(self):
        if self.report_mode == "date":
            self.show_date_report()
        else:
            self.refresh_shifts()
