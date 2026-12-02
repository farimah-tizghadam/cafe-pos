from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import database
from menu_sync import LocalCatalog, MANIFEST
from website_content import (load_content, original_content, prepare_website_image, save_content,
                             save_product_description, validate_content)


class WebsiteContentTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / "cafe.db"
        scope = patch.object(database, "get_database_path", return_value=self.database)
        scope.start()
        self.addCleanup(scope.stop)
        database.initialize_database()

    def photo(self, name, color):
        path = self.root / f"{name}.png"
        Image.new("RGB", (1440, 1000), color).save(path)
        return prepare_website_image(path, "heroMain")

    def test_edit_restart_replace_photo_and_restore(self):
        self.assertEqual(load_content(), (None, {}))
        catalog = LocalCatalog()
        _, legacy = catalog.refresh()
        self.assertNotIn("content", json.loads(legacy[MANIFEST]))
        database.add_products("قهوه", 100, description="توضیحات عمومی")
        save_content({**original_content(), "welcome": "خوش آمدید"}, {"heroMain": self.photo("old", "red")})
        initial, files = catalog.refresh()
        payload = json.loads(files[MANIFEST])
        self.assertEqual(payload["products"][0]["description"], "توضیحات عمومی")
        self.assertEqual(payload["content"]["fields"]["welcome"], "خوش آمدید")
        old_photo = payload["content"]["images"]["heroMain"]
        self.assertIn(f"catalog/photos/{old_photo}.webp", files)
        self.assertEqual(LocalCatalog().refresh()[0], initial)
        backup = self.root / "backup.db"
        database.backup_database(backup)
        save_content({**original_content(), "address": "نشانی عمومی"}, {"heroMain": self.photo("new", "blue")})
        save_product_description(1, "توضیح تازه")
        replacement, files = catalog.refresh()
        payload = json.loads(files[MANIFEST])
        self.assertNotEqual(replacement, initial)
        self.assertNotEqual(payload["content"]["images"]["heroMain"], old_photo)
        self.assertEqual(payload["products"][0]["description"], "توضیح تازه")
        database.restore_database(backup)
        self.assertEqual(LocalCatalog().refresh()[0], initial)

    def test_additive_schema_updates_existing_installation(self):
        database.add_products("محصول قبلی", 100)
        database.open_cashier_session()
        with closing(database.connect()) as connection, connection:
            time = connection.execute("SELECT opened_at FROM cashier_sessions").fetchone()[0]
            self.assertIsInstance(datetime.fromisoformat(time), datetime)
            for table in ("website_images", "website_product_copy", "website_content"):
                connection.execute(f"DROP TABLE {table}")
        database.initialize_database()
        self.assertEqual(load_content(), (None, {}))
        self.assertEqual(database.get_product(), [(1, "محصول قبلی", 100)])
        with closing(database.connect()) as connection:
            self.assertEqual(connection.execute("SELECT opened_at FROM cashier_sessions").fetchone()[0], time)

    def test_rejects_bad_urls_hours_and_images_without_changing_content(self):
        valid = original_content()
        save_content(valid, {})
        for key, value in (("map", "javascript:alert(1)"), ("socials", "پیوند | شناسه | https://x@y.example"),
                           ("hours", "هر روز | ۲۷:۰۰ | ۰۳:۰۰"), ("name", "")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_content({**valid, key: value})
        with self.assertRaises(OSError):
            save_content(valid, {"heroMain": b"not an image"})
        self.assertEqual(load_content(), (valid, {}))
