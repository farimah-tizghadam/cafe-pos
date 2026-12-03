import base64
import json
import tempfile
import unittest
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from PIL import Image

import database
import menu_sync as sync
from menu_target import MenuTarget, load_menu_target
from product_photos import prepare_product_photo


TARGET = MenuTarget("demo-cafe/demo-menu", "production-pages", "https://demo-cafe.github.io/demo-menu/")

def blob_id(body):
    return sha1(f"blob {len(body)}\0".encode() + body).hexdigest()


class GitHub:
    def __init__(self):
        self.tree = {sync.MANIFEST: "old", sync.CATEGORY_CAPABILITY: "ready", "index.html": "protected"}
        self.blobs = {}
        self.head = "old-head"
        self.next_tree = None
        self.offline = False
        self.conflict = False
        self.publishes = 0
        self.live_revision = "old"
        self.stop = Event()

    def request(self, method, url, *, token=None, data=None, headers=None):
        if self.offline:
            raise URLError("Offline")
        if url.startswith(TARGET.public_url):
            assert token is None
            return {"schema": 1, "revision": self.live_revision}
        assert token == "test-token"
        path = url.removeprefix(TARGET.api_url + "/git/")
        if method == "GET":
            if path == "ref/heads/production-pages":
                return {"object": {"sha": self.head}}
            if path == "commits/" + self.head:
                return {"tree": {"sha": "base-tree"}}
            if path == "trees/base-tree?recursive=1":
                return {"truncated": False, "tree": [
                    {"path": p, "sha": sha, "type": "blob"} for p, sha in self.tree.items()
                ]}
        if (method, path) == ("POST", "blobs"):
            body = base64.b64decode(data["content"])
            digest = blob_id(body)
            self.blobs[digest] = body
            return {"sha": digest}
        if (method, path) == ("POST", "trees"):
            assert data["base_tree"] == "base-tree"
            self.next_tree = {**self.tree, **{entry["path"]: entry["sha"] for entry in data["tree"]}}
            return {"sha": "next-tree"}
        if (method, path) == ("POST", "commits"):
            assert data["parents"] == [self.head]
            return {"sha": f"next-{self.publishes}"}
        if (method, path) == ("PATCH", "refs/heads/production-pages"):
            assert data["force"] is False
            if self.conflict:
                raise HTTPError(url, 422, "Conflict", {}, BytesIO())
            self.publishes += 1
            self.head = data["sha"]
            self.tree = self.next_tree
            return {"object": {"sha": self.head}}
        raise AssertionError((method, path))


class MenuSyncTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = self.root / "cafe.db"
        paths = patch.object(database, "get_database_path", return_value=self.db)
        paths.start()
        self.addCleanup(paths.stop)
        database.initialize_database()
        self.github = GitHub()
        self.publisher = sync.MenuPublisher(TARGET, lambda: "test-token")
        self.publisher.request = self.github.request
        self.catalog = sync.LocalCatalog()

    def photo(self, color):
        path = self.root / "photo.png"
        Image.new("RGB", (1000, 500), color).save(path)
        photo = prepare_product_photo(path)
        path.unlink()
        return photo

    def test_atomic_publish_uses_public_fields_only_and_preserves_sales(self):
        database.add_products("لاته", 123000, "قهوه گرم", self.photo("red"))
        database.add_products("غیرفعال", 9000, "سایر")
        database.delete_product(2)
        database.open_cashier_session()
        sale = database.save_order(
            database.get_open_cashier_session(), 123000,
            [{"product_id": 1, "price": 123000, "quantity": 1}], payment_method="cash",
        )
        self.github.offline = True
        database.rename_product(1, "لاته سرد")
        database.update_product_category(1, "قهوه سرد")
        database.update_product_price(1, 145000)
        database.update_product_photo(1, self.photo("blue"))
        revision, files = self.catalog.refresh()
        with self.assertRaises(URLError):
            self.publisher.publish(files)
        self.assertEqual(self.github.publishes, 0)
        self.assertEqual(database.get_order_items(sale), [("لاته", 1, 123000)])
        self.github.offline = False
        self.github.conflict = True
        with self.assertRaises(HTTPError):
            self.publisher.publish(files)
        self.assertEqual(self.github.tree[sync.MANIFEST], "old")
        self.github.conflict = False
        self.assertTrue(self.publisher.publish(files))
        self.assertEqual(self.github.tree["index.html"], "protected")
        published = json.loads(self.github.blobs[self.github.tree[sync.MANIFEST]])
        self.assertEqual(published["revision"], revision)
        product = published["products"][0]
        self.assertEqual(len(published["products"]), 1)
        self.assertEqual(set(product), {"id", "name", "price", "category", "categoryId", "photo"})
        self.assertEqual((product["name"], product["price"], product["category"]), ("لاته سرد", 145000, "قهوه سرد"))
        for suffix, max_width in (("", 640), ("-384", 384)):
            name = f"catalog/photos/{product['photo']}{suffix}.webp"
            with Image.open(BytesIO(self.github.blobs[self.github.tree[name]])) as image:
                self.assertEqual(image.format, "WEBP")
                self.assertLessEqual(max(image.size), max_width)
        self.assertFalse(self.publisher.is_live(revision))
        self.github.live_revision = revision
        self.assertTrue(self.publisher.is_live(revision))
        self.assertEqual(sync.LocalCatalog().refresh(), (revision, files))
        self.assertTrue(self.publisher.publish(files))
        self.assertEqual(self.github.publishes, 1)
        database.delete_product(1)
        self.assertTrue(self.publisher.publish(self.catalog.refresh()[1]))
        self.assertEqual(json.loads(self.github.blobs[self.github.tree[sync.MANIFEST]])["products"], [])

    def test_waits_for_compatible_website_before_publishing(self):
        del self.github.tree[sync.CATEGORY_CAPABILITY]
        _, files = self.catalog.refresh()
        with self.assertRaisesRegex(sync.CatalogError, "نسخهٔ سازگار"):
            self.publisher.publish(files)
        self.assertEqual(self.github.publishes, 0)
        self.assertEqual(self.github.blobs, {})

    def test_only_allowlisted_paths_and_explicit_production_opt_in(self):
        with self.assertRaises(sync.CatalogError):
            self.publisher.publish({sync.MANIFEST: b"{}", "cafe.db": b"private"})
        self.assertIsNone(load_menu_target(self.db))
        (self.root / "menu-sync.json").write_text("{}", encoding="utf-8")
        (self.root / "menu-preview.json").write_text('{"publish_sample_catalog":true}', encoding="utf-8")
        self.assertIsNone(load_menu_target(self.db))
        config = self.root / "menu-production.json"
        config.write_text('{"enable_publishing":false}', encoding="utf-8")
        self.assertIsNone(load_menu_target(self.db))
        config.write_text('{"enable_publishing":true}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load_menu_target(self.db)
        settings = {"enable_publishing": True, "repository": TARGET.repository, "branch": TARGET.branch,
                    "public_url": TARGET.public_url}
        config.write_text(json.dumps(settings), encoding="utf-8")
        self.assertEqual(load_menu_target(self.db), TARGET)
        config.write_text(json.dumps({**settings, "repository": "Demo-Cafe/Test-Menu",
                                      "public_url": "https://demo-cafe.github.io/Test-Menu/"}), encoding="utf-8")
        self.assertEqual(load_menu_target(self.db).public_url, "https://demo-cafe.github.io/Test-Menu/")
        for override in ({"branch": "main"}, {"public_url": "https://another-cafe.github.io/"},
                         {"repository": "demo-cafe/../another"}, {"token": "private"}):
            config.write_text(json.dumps({**settings, **override}), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_menu_target(self.db)
        with self.assertRaises(ValueError):
            sync.checked_token("ghp_example_classic_token")

    def test_database_paths_and_tokens_are_isolated_per_installation(self):
        from contextlib import closing

        second = self.root / "other-install"
        second.mkdir()
        other_db = second / "cafe.db"
        database.add_products("قهوه", 125000)
        database.open_cashier_session()
        database.save_order(database.get_open_cashier_session(), 125000,
                            [{"product_id": 1, "price": 125000, "quantity": 1}],
                            payment_method="cash")
        with patch.object(database, "get_database_path", return_value=other_db):
            database.initialize_database()
            self.assertEqual(database.get_product(), [])
            database.add_products("چای", 88000)
            with closing(database.connect()) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone(), (0,))
        self.assertEqual(database.get_product()[0][1], "قهوه")

        # A fake vault records which local credential is read or written.
        vault = {}
        class Vault:
            def set_password(self, service, account, token):
                vault[(service, account)] = token

            def get_password(self, service, account):
                return vault.get((service, account))

        with patch.object(sync, "load_menu_target", return_value=TARGET), \
             patch.object(sync, "Thread"), patch.object(sync, "credential_vault", return_value=Vault()):
            with patch.object(sync, "get_database_path", return_value=self.db):
                first = sync.MenuSync()
            with patch.object(sync, "get_database_path", return_value=other_db):
                other = sync.MenuSync()
            first.save_token("github_pat_fixture_one")
            self.assertIsNone(other.read_token())
            other.save_token("github_pat_fixture_two")
            self.assertEqual(first.read_token(), "github_pat_fixture_one")
            self.assertEqual(other.read_token(), "github_pat_fixture_two")
            alternate = MenuTarget("another-cafe/another-cafe.github.io", "production-pages",
                                   "https://another-cafe.github.io/")
            self.assertNotEqual(TARGET.credential_service(self.db), alternate.credential_service(self.db))

    def test_pages_batch_limit_uses_last_remote_commit(self):
        from datetime import datetime, timezone

        database.add_products("چای", 75000)
        _, files = self.catalog.refresh()
        original = self.github.request
        def with_recent_commit(method, url, **kwargs):
            response = original(method, url, **kwargs)
            if method == "GET" and "/git/commits/" in url:
                response.update(message=sync.COMMIT_MESSAGE,
                                committer={"date": datetime.now(timezone.utc).isoformat()})
            return response
        self.publisher.request = with_recent_commit
        with self.assertRaises(sync.PublicationDeferred):
            self.publisher.publish(files)
        self.assertEqual(self.github.publishes, 0)
        self.assertEqual(self.github.blobs, {})

    def test_worker_automatically_retries_and_distinguishes_pages(self):
        database.add_products("چای", 75000, "چای و دمنوش")
        self.github.offline = True
        with patch.object(sync, "load_menu_target", return_value=None):
            service = sync.MenuSync()
        thread = Thread(target=service.run, args=(self.publisher,), daemon=True)
        def cleanup():
            service.stop()
            thread.join(2)
        self.addCleanup(cleanup)
        thread.start()
        self.wait_for(lambda: service.get_status() == sync.RETRYING)
        self.github.offline = False
        database.update_product_price(1, 85000)
        revision, _ = self.catalog.refresh()
        self.wait_for(lambda: service.get_status() == sync.PENDING_DEPLOY)
        self.github.live_revision = revision
        self.wait_for(lambda: service.get_status() == sync.SYNCED)

    def wait_for(self, condition):
        until = monotonic() + 22
        while monotonic() < until:
            if condition():
                return
            sleep(0.05)
        self.fail("Timed out waiting for sync")
