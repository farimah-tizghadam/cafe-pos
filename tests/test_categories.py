from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import categories
import database
from menu_sync import LocalCatalog, MANIFEST


class CategoryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "cafe.db"
        scope = patch.object(database, "get_database_path", return_value=self.path)
        scope.start()
        self.addCleanup(scope.stop)

    def test_pizza_offline_assignment_rename_reorder_visibility_and_reassignment(self):
        database.initialize_database()
        pizza = categories.save_category("پیتزا", "پیتزای تازه")
        with self.assertRaises(ValueError):
            categories.save_category("  پیتزا  ", "")
        with self.assertRaises(ValueError):
            categories.save_category(" \u200c ", "")
        with BytesIO() as photo:
            Image.new("RGB", (50, 50), "red").save(photo, "JPEG")
            database.add_products("پیتزا سبزیجات", 250000, pizza, ("digest", photo.getvalue()))
        self.assertEqual(database.get_products_with_categories(sellable=True), [(1, "پیتزا سبزیجات", 250000, "پیتزا")])
        catalog = LocalCatalog()
        start_revision, files = catalog.refresh()
        manifest = json.loads(files[MANIFEST])
        self.assertEqual(manifest["products"][0]["categoryId"], pizza)
        self.assertEqual(next(row["description"] for row in manifest["categories"] if row["id"] == pizza), "پیتزای تازه")
        self.assertEqual(len(files), 3)
        database.open_cashier_session()
        order = database.save_order(database.get_open_cashier_session(), 250000,
                                    [{"product_id": 1, "quantity": 1, "price": 250000}], payment_method="cash")
        categories.move_category(pizza, -1)
        self.assertNotEqual(catalog.refresh()[0], start_revision)
        self.assertEqual(categories.list_categories()[-2][0], pizza)
        categories.save_category("پیتزای کافه", "داغ", pizza)
        self.assertEqual(database.get_products_with_categories()[0][3], "پیتزای کافه")
        self.assertEqual(json.loads(catalog.refresh()[1][MANIFEST])["products"][0]["categoryId"], pizza)
        categories.set_category_active(pizza, False)
        self.assertEqual(database.get_products_with_categories(sellable=True), [])
        hidden = json.loads(catalog.refresh()[1][MANIFEST])
        self.assertEqual(hidden["products"], [])
        self.assertFalse(next(row["active"] for row in hidden["categories"] if row["id"] == pizza))
        self.assertEqual(categories.category_product_count(pizza), 1)
        with self.assertRaises(ValueError):
            categories.delete_category(pizza)
        target = categories.save_category("غذای ویژه", "")
        categories.delete_category(pizza, target)
        self.assertEqual(database.get_products_with_categories()[0][3], "غذای ویژه")
        self.assertEqual(database.get_order_items(order), [("پیتزا سبزیجات", 1, 250000)])
        self.assertEqual(json.loads(catalog.refresh()[1][MANIFEST])["products"][0]["categoryId"], target)
        database.delete_product(1)
        with self.assertRaises(ValueError):
            categories.delete_category(target)
        empty = categories.save_category("خالی", "")
        categories.delete_category(empty)
        self.assertNotIn(empty, [row[0] for row in categories.list_categories()])

    def test_migrate_version_one_and_keep_pre_migration_backup(self):
        database.migrate_schema()
        with closing(database.connect()) as db, db:
            database.ensure_website_tables(db)
            db.execute("PRAGMA user_version=1")
            db.execute("INSERT INTO products(name,price,category,is_active) VALUES ('محصول',100,'دستهٔ قدیمی',0)")
            db.execute("INSERT INTO product_photos VALUES (1,'digest',?)", (b"photo",))
            db.execute("INSERT INTO website_content VALUES (1,?)", (json.dumps({
                "name": "کافه", "categoryTitle:دستهٔ قدیمی": "عنوان پیشین",
                "categoryText:دستهٔ قدیمی": "متن پیشین"
            }, ensure_ascii=False),))
        database.initialize_database()
        database.initialize_database()
        [backup] = self.path.parent.glob("database_backups/*.db")
        import sqlite3
        with closing(sqlite3.connect(backup)) as before, closing(database.connect()) as after:
            self.assertEqual(before.execute("PRAGMA user_version").fetchone(), (1,))
            self.assertEqual(after.execute("PRAGMA user_version").fetchone(), (2,))
            self.assertEqual(after.execute("SELECT c.name,c.description,p.is_active FROM products AS p "
                                           "JOIN categories AS c ON c.id=p.category_id").fetchone(),
                             ("عنوان پیشین", "متن پیشین", 0))
            self.assertEqual(after.execute("SELECT * FROM product_photos").fetchall(),
                             before.execute("SELECT * FROM product_photos").fetchall())
