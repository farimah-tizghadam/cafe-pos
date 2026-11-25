import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from PIL import Image

import database
import menu_sync
from product_photos import prepare_product_photo


class LocalSupabase:
    """Emulate the Auth, Storage and PostgREST responses used by the publisher."""

    def __init__(self):
        self.photos = {}
        self.products = []
        self.offline = Event()
        self.fail_snapshot = False
        self.login_count = 0

    def open(self, request, timeout):
        from io import BytesIO

        if self.offline.is_set():
            raise URLError("POS network unavailable")
        assert request.get_header("Apikey") == "sb_publishable_test"
        path = request.selector
        if path == "/auth/v1/token?grant_type=password":
            assert request.get_method() == "POST"
            assert not request.has_header("Authorization")
            assert json.loads(request.data) == {
                "email": "publisher@example.com", "password": "fake-test-password"
            }
            self.login_count += 1
            return BytesIO(b'{"access_token":"test-user-jwt","expires_in":3600}')

        if path.startswith("/storage/v1/object/public/"):
            assert request.get_method() == "HEAD"
            assert not request.has_header("Authorization")
            assert path.rsplit("/", 1)[-1] in self.photos
            return BytesIO()

        assert request.get_header("Authorization") == "Bearer test-user-jwt"
        if path.startswith("/storage/v1/object/cafe-menu-photos/"):
            assert request.get_method() == "POST"
            assert request.get_header("X-upsert") == "false"
            name = path.rsplit("/", 1)[-1]
            if name in self.photos:
                raise HTTPError(request.full_url, 409, "Duplicate", {},
                                BytesIO(b'{"error":"Duplicate"}'))
            self.photos[name] = request.data
            return BytesIO()

        assert path == "/rest/v1/cafe_menu?on_conflict=id"
        assert request.get_method() == "POST"
        assert request.get_header("Prefer") == "resolution=merge-duplicates,return=minimal"
        if self.fail_snapshot:
            raise HTTPError(request.full_url, 503, "Unavailable", {}, BytesIO())
        snapshot = json.loads(request.data)
        assert snapshot["id"] == 1
        assert all(not p["photo"] or p["photo"] + ".jpg" in self.photos
                   for p in snapshot["products"])
        self.products = snapshot["products"]
        return BytesIO()


class MenuSyncTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        path = self.root / "cafe.db"
        database_path = patch.object(database, "get_database_path", return_value=path)
        database_path.start()
        self.addCleanup(database_path.stop)
        with sqlite3.connect(path) as connection:
            connection.execute("""
                CREATE TABLE products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    price INTEGER NOT NULL, is_active INTEGER NOT NULL DEFAULT 1
                )
            """)
            connection.execute("INSERT INTO products (name, price) VALUES ('Old item', 5000)")
        database.initialize_database()
        self.supabase = LocalSupabase()
        self.config = menu_sync.MenuConfig(
            "https://cafe.github.io/menu/",
            "https://test.supabase.co",
            "sb_publishable_test",
            "publisher@example.com",
        )

    def photo(self, color):
        path = self.root / "photo.png"
        Image.new("RGB", (800, 450), color).save(path)
        photo = prepare_product_photo(path)
        path.unlink()
        return photo

    def publisher(self):
        publisher = menu_sync.MenuPublisher(self.config, lambda: "fake-test-password")
        publisher.opener = self.supabase
        return publisher

    def test_snapshot_retries_and_keeps_previous_menu_until_commit(self):
        first = self.photo("red")
        database.add_products("لاته", 120000, "قهوه گرم", first)
        publisher = self.publisher()
        self.assertTrue(publisher.publish(lambda: None))
        self.assertFalse(publisher.publish(lambda: None))
        old_menu = self.supabase.products.copy()
        self.assertEqual([p["name"] for p in old_menu], ["Old item", "لاته"])

        self.supabase.offline.set()
        database.rename_product(2, "لاته سرد")
        database.update_product_price(2, 145000)
        database.update_product_category(2, "قهوه سرد")
        second = self.photo("blue")
        database.update_product_photo(2, second)
        database.delete_product(1)
        database.open_cashier_session()
        order = database.save_order(
            database.get_open_cashier_session(), 145000,
            [{"product_id": 2, "price": 145000, "quantity": 1}], payment_method="cash",
        )
        self.assertGreater(order, 0)
        with self.assertRaises(URLError):
            publisher.publish(lambda: None)
        self.assertEqual(self.supabase.products, old_menu)

        self.supabase.offline.clear()
        self.supabase.fail_snapshot = True
        with self.assertRaises(HTTPError):
            publisher.publish(lambda: None)
        self.assertEqual(self.supabase.products, old_menu)
        self.assertEqual(self.supabase.photos[second[0] + ".jpg"], second[1])

        self.supabase.fail_snapshot = False
        # Restart after storage wrote the file but before the catalog acknowledged it.
        self.assertTrue(self.publisher().publish(lambda: None))
        self.assertEqual(self.supabase.products, [
            {"id": 2, "name": "لاته سرد", "price": 145000, "category": "قهوه سرد",
             "available": True, "photo": second[0]},
        ])
        backup = self.root / "backup.db"
        database.backup_database(backup)
        with sqlite3.connect(backup) as connection:
            self.assertEqual(
                connection.execute("SELECT digest, jpeg FROM product_photos").fetchone(),
                second,
            )
        database.delete_product(2)
        self.assertTrue(publisher.publish(lambda: None))
        self.assertEqual(self.supabase.products, [])

    def test_renaming_does_not_change_receipt_history(self):
        database.open_cashier_session()
        order = database.save_order(
            database.get_open_cashier_session(), 5000,
            [{"product_id": 1, "price": 5000, "quantity": 1}], payment_method="cash",
        )
        with sqlite3.connect(self.root / "cafe.db") as connection:
            connection.execute("ALTER TABLE order_items DROP COLUMN product_name")
        database.initialize_database()
        database.rename_product(1, "Renamed item")
        self.assertEqual(database.get_order_items(order), [("Old item", 1, 5000)])
        self.assertEqual(database.get_direct_sale_receipt(order)["items"], [("Old item", 1, 5000)])
        second_order = database.save_order(
            database.get_open_cashier_session(), 5000,
            [{"product_id": 1, "price": 5000, "quantity": 1}], payment_method="cash",
        )
        database.rename_product(1, "Third name")
        self.assertEqual(database.get_order_items(second_order), [("Renamed item", 1, 5000)])

    def test_background_worker_retries_when_connection_returns(self):
        self.supabase.offline.set()
        with patch.object(menu_sync, "load_menu_config", return_value=self.config), \
             patch.object(menu_sync.MenuSync, "read_password", return_value="fake-test-password"), \
             patch.object(menu_sync, "build_opener", return_value=self.supabase):
            sync = menu_sync.MenuSync()
        self.addCleanup(sync.stop)
        self.wait_for(lambda: "محفوظ" in sync.get_status())
        database.update_product_price(1, 25000)
        self.supabase.offline.clear()
        self.wait_for(lambda: sync.get_status() == menu_sync.SYNCED)
        self.assertEqual(self.supabase.products[0]["price"], 25000)
        self.assertEqual(sync.url, self.config.public_url)

    def test_configuration_accepts_pages_subpath_and_rejects_secret_key(self):
        settings = vars(self.config).copy()
        path = self.root / "menu-sync.json"
        path.write_text(json.dumps(settings), encoding="utf-8")
        with patch.object(menu_sync, "get_database_path", return_value=self.root / "cafe.db"):
            self.assertEqual(menu_sync.load_menu_config(), self.config)
            settings["publishable_key"] = "sb_secret_should_never_be_used"
            path.write_text(json.dumps(settings), encoding="utf-8")
            with self.assertRaises(ValueError):
                menu_sync.load_menu_config()

    def wait_for(self, predicate):
        until = monotonic() + 15
        while monotonic() < until:
            if predicate():
                return
            sleep(0.05)
        self.fail("Timed out waiting for menu sync")


if __name__ == "__main__":
    unittest.main()
