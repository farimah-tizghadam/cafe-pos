from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import database
from jalali_calendar import format_date, format_timestamp, parse_date


class JalaliCalendarTests(unittest.TestCase):
    def test_nowruz_and_leap_esfand(self):
        for jalali, gregorian in (
            ("۱۳۹۹/۱۲/۳۰", date(2021, 3, 20)),
            ("۱۴۰۰/۰۱/۰۱", date(2021, 3, 21)),
            ("۱۴۰۲/۱۲/۲۹", date(2024, 3, 19)),
            ("۱۴۰۳/۰۱/۰۱", date(2024, 3, 20)),
            ("۱۴۰۳/۱۲/۳۰", date(2025, 3, 20)),
            ("۱۴۰۴/۰۱/۰۱", date(2025, 3, 21)),
            ("۱۴۰۵/۰۱/۰۱", date(2026, 3, 21)),
            ("۱۴۰۵/۰۶/۳۱", date(2026, 9, 22)),
            ("۱۴۰۵/۰۷/۰۱", date(2026, 9, 23)),
        ):
            with self.subTest(jalali=jalali):
                self.assertEqual(parse_date(jalali), gregorian)
                self.assertEqual(format_date(gregorian), jalali)

    def test_digits_and_validation(self):
        self.assertEqual(parse_date(" 140۳/٠١/۰۱ "), date(2024, 3, 20))
        for value in ("1400/12/30", "1403/07/31", "1403/13/01", "1403/01/00",
                      "1403/1/1", "1403-01-01", "2024-03-20", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_date(value)

    def test_local_time_and_legacy_strings(self):
        self.assertEqual(format_timestamp("2025-03-21 23:59:59.999999"), "۱۴۰۴/۰۱/۰۱ ۲۳:۵۹:۵۹")
        self.assertEqual(format_timestamp("2025-03-21T00:00:00"), "۱۴۰۴/۰۱/۰۱ ۰۰:۰۰:۰۰")
        self.assertEqual(format_timestamp("2025-03-21"), "۱۴۰۴/۰۱/۰۱")
        self.assertEqual(format_timestamp(None), "—")


class JalaliReportTests(unittest.TestCase):
    def test_sales_and_refunds_include_both_endpoints_in_order(self):
        with TemporaryDirectory() as folder, patch.object(
            database, "get_database_path", return_value=Path(folder) / "cafe.db"
        ):
            database.initialize_database()
            database.add_products("قهوه", 100)
            database.open_cashier_session()
            session = database.get_open_cashier_session()
            items = [{"product_id": 1, "quantity": 1, "price": 100}]
            database.add_cafe_table("میز")
            bill = database.open_table_bill(1)
            database.save_order(session, 100, items, bill_id=bill)
            database.close_table_bill(bill, session, payment_method="cash")
            stamps = (
                "2025-03-19 23:59:59.999999",
                "2025-03-20 00:00:00",
                "2025-03-21 23:59:59.999999",
                "2025-03-22 00:00:00",
            )
            for stamp in stamps:
                sale = database.save_order(session, 100, items, payment_method="card")
                database.refund_direct_sale(sale, "تست", "card")
                with closing(database.connect()) as conn, conn:
                    conn.execute("UPDATE orders SET created_at=? WHERE id=?", (stamp, sale))
                    conn.execute("UPDATE refunds SET refunded_at=? WHERE order_id=?", (stamp, sale))
            with closing(database.connect()) as conn, conn:
                conn.execute("UPDATE table_bills SET paid_at=? WHERE id=?", ("2025-03-21 10:00:00", bill))
            start = parse_date("۱۳۹۳/۱۲/۲۹")  # A separate old date must still parse.
            self.assertEqual(start, date(2015, 3, 20))
            start, end = [parse_date(value).isoformat() for value in ("۱۴۰۳/۱۲/۳۰", "1404/01/01")]
            sales = database.get_orders_by_date(start, end)
            self.assertEqual([row[4] for row in sales], [stamps[2], "2025-03-21 10:00:00", stamps[1]])
            self.assertEqual([row[0] for row in sales], ["order", "table", "order"])
            self.assertEqual(len(database.get_orders_by_date(end, end)), 2)
            self.assertEqual(database.get_refund_total_by_date(start, end), 200)
            self.assertEqual(database.get_refunds_by_method_and_date(start, end)["card"], 200)
            self.assertEqual(database.get_sale_refund_time("order", sales[0][1]), stamps[2])
