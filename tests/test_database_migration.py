import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database


class ProductionMigrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cafe.db"
        target = patch.object(database, "get_database_path", return_value=self.path)
        target.start()
        self.addCleanup(target.stop)

    def legacy_database(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.executescript("""
                CREATE TABLE products (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL, price INTEGER NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE cashier_sessions (
                    id INTEGER PRIMARY KEY, status INTEGER NOT NULL,
                    opened_at TEXT NOT NULL, closed_at TEXT
                );
                CREATE TABLE orders (
                    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, total INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE order_items (
                    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL, quantity INTEGER NOT NULL, price INTEGER NOT NULL
                );
                INSERT INTO products VALUES (7, 'قهوه ثبت‌شده', 120000, 1);
                INSERT INTO cashier_sessions VALUES (3, 0, '2026-01-01', '2026-01-01');
                INSERT INTO orders VALUES (11, 3, 240000, '2026-01-01');
                INSERT INTO order_items VALUES (1, 11, 7, 2, 120000);
            """)

    def backups(self):
        return list(self.path.parent.glob("database_backups/cafe_before_migration_*.db"))

    def test_legacy_migration_backup_rollback_and_idempotence(self):
        self.legacy_database()
        database.initialize_database()
        self.assertEqual(database.get_order_items(11), [("قهوه ثبت‌شده", 2, 120000)])
        database.rename_product(7, "نام تازه")
        self.assertEqual(database.get_order_items(11), [("قهوه ثبت‌شده", 2, 120000)])
        restored = self.path.with_name("rollback.db")
        [backup] = self.backups()
        database.copy_database_snapshot(backup, restored)
        with closing(sqlite3.connect(restored)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (0,))
            self.assertEqual(connection.execute("SELECT name FROM products WHERE id = 7").fetchone(),
                             ("قهوه ثبت‌شده",))
            self.assertEqual(connection.execute("SELECT total FROM orders WHERE id = 11").fetchone(),
                             (240000,))
            self.assertNotIn("product_name", {r[1] for r in connection.execute("PRAGMA table_info(order_items)")})
        with self.assertRaises(FileExistsError):
            database.copy_database_snapshot(backup, self.path)
        database.initialize_database()
        self.assertEqual(self.backups(), [backup])
        self.assertEqual(database.get_product(), [(7, "نام تازه", 120000)])

    def test_prior_full_pos_keeps_products_photos_sales_bills_refunds_and_settings(self):
        database.migrate_schema()  # Same unversioned schema used by the previous POS.
        with closing(database.connect()) as connection, connection:
            connection.executemany("INSERT INTO products(name,price,category) VALUES (?,?,?)", (
                ("قهوه", 100000, "قهوه گرم"), ("چای", 70000, "چای و دمنوش")))
            connection.execute("INSERT INTO product_photos VALUES (1, 'digest', ?)", (b"photo bytes",))
        database.delete_product(2)
        database.update_cafe_settings("کافه", "نشانی", "1234", 58)
        database.open_cashier_session()
        session = database.get_open_cashier_session()
        items = [{"product_id": 1, "price": 100000, "quantity": 2}]
        sale = database.save_order(session, 200000, items, payment_method="cash")
        database.add_cafe_table("میز ۱")
        bill = database.open_table_bill(1)
        database.save_order(session, 200000, items, bill_id=bill)
        database.close_table_bill(bill, session, "card")
        database.refund_direct_sale(sale, "بستن نمونه", "cash")
        before_receipts = (database.get_direct_sale_receipt(sale), database.get_table_receipt(bill))

        def database_rows(path):
            with closing(sqlite3.connect(path)) as connection:
                return {
                    table: connection.execute(
                        f"SELECT {('id,name,price,is_active,category,image_path' if table == 'products' else '*')} "
                        f"FROM {table} ORDER BY rowid").fetchall()
                    for table in ("products", "product_photos", "cashier_sessions", "orders",
                                  "order_items", "cafe_tables", "table_bills", "refunds", "cafe_settings")
                }

        before = database_rows(self.path)
        database.initialize_database()
        [backup] = self.backups()
        self.assertEqual(database_rows(backup), before)
        self.assertEqual(database_rows(self.path), before)
        self.assertEqual((database.get_direct_sale_receipt(sale), database.get_table_receipt(bill)),
                         before_receipts)

    def test_backup_failure_prevents_migration(self):
        self.legacy_database()
        with patch.object(database, "copy_database_snapshot", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                database.initialize_database()
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT name FROM products").fetchone(), ("قهوه ثبت‌شده",))
            self.assertNotIn("category", {r[1] for r in connection.execute("PRAGMA table_info(products)")})

    def test_migration_failure_rolls_back_schema_and_history(self):
        self.legacy_database()
        with patch.object(database, "add_payment_method_to_orders", side_effect=sqlite3.OperationalError("failure")):
            with self.assertRaises(sqlite3.OperationalError):
                database.initialize_database()
        self.assertEqual(len(self.backups()), 1)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (0,))
            self.assertNotIn("category", {r[1] for r in connection.execute("PRAGMA table_info(products)")})
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM order_items").fetchone(), (1,))

    def test_wal_backup_includes_committed_changes(self):
        self.legacy_database()
        with closing(sqlite3.connect(self.path)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute("UPDATE products SET price = 170000 WHERE id = 7")
            writer.commit()
            self.assertGreater(self.path.with_name("cafe.db-wal").stat().st_size, 0)
            database.initialize_database()
        [backup] = self.backups()
        with closing(sqlite3.connect(backup)) as connection:
            self.assertEqual(connection.execute("SELECT price FROM products").fetchone(), (170000,))
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("delete",))
        self.assertEqual(database.get_product(), [(7, "قهوه ثبت‌شده", 170000)])

    def test_new_database_and_unsupported_schema(self):
        database.initialize_database()
        self.assertEqual(self.backups(), [])
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA user_version = 99")
        with self.assertRaises(ValueError):
            database.initialize_database()
        self.assertEqual(self.backups(), [])
