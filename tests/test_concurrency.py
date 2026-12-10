from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import database
from menu_sync import LocalCatalog, MenuPublisher, MenuSync
from menu_target import MenuTarget
from profile_lock import ProfileInUse, lock_profile


class ConcurrencyTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "cafe.db"
        scope = patch.object(database, "get_database_path", return_value=self.path)
        scope.start()
        self.addCleanup(scope.stop)

    def test_second_launch_cannot_use_same_profile_and_can_retry(self):
        def probe():
            return subprocess.run([sys.executable, "-c", """
import sys
from profile_lock import lock_profile, ProfileInUse
try:
    with lock_profile(sys.argv[1]):
        pass
except ProfileInUse:
    sys.exit(12)
""", str(self.path)], timeout=15).returncode
        with lock_profile(self.path):
            self.assertEqual(probe(), 12)
            with self.assertRaises(ProfileInUse):
                with lock_profile(self.path):
                    self.fail("Duplicate lock")
        self.assertEqual(probe(), 0)

    def test_external_migration_lock_and_retry_preserve_database(self):
        database.migrate_schema()
        with closing(database.connect()) as writer, writer:
            writer.execute("PRAGMA user_version=1")
            writer.execute("INSERT INTO products(name,price,category) VALUES ('Tea', 123, 'چای')")
        with closing(database.connect()) as writer:
            writer.execute("BEGIN EXCLUSIVE")
            with patch.object(database, "STARTUP_BUSY_TIMEOUT", .04):
                with self.assertRaises(sqlite3.OperationalError) as raised:
                    database.initialize_database()
            self.assertTrue(database.is_database_busy(raised.exception))
            self.assertFalse(any(self.path.parent.glob("database_backups/*.db")))
            writer.rollback()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: database.initialize_database(), range(2)))
        self.assertEqual(len(list(self.path.parent.glob("database_backups/*.db"))), 1)
        self.assertEqual(database.get_products_with_categories(), [(1, "Tea", 123, "چای")])

    def test_current_schema_startup_and_sync_can_read_during_reserved_write(self):
        database.initialize_database()
        catalog = LocalCatalog()
        with closing(database.connect()) as writer:
            writer.execute("BEGIN IMMEDIATE")
            with patch.object(database, "STARTUP_BUSY_TIMEOUT", .04):
                database.initialize_database()
            self.assertTrue(catalog.refresh()[0])
            writer.rollback()
        with closing(database.connect()) as connection:
            connection.execute("BEGIN EXCLUSIVE")
            connection.rollback()

    def test_concurrent_cashier_open_remains_single(self):
        database.initialize_database()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: database.open_cashier_session(), range(8)))
        with closing(database.connect()) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM cashier_sessions WHERE status=1")
                             .fetchone(), (1,))

    def test_worker_closes_snapshot_before_network_and_joins(self):
        database.initialize_database()
        entered = Event()
        worker = MenuSync()

        class Publisher:
            def publish(self, files, should_stop):
                # If the read transaction escaped the snapshot, this would fail.
                with closing(sqlite3.connect(self_path, timeout=.05)) as connection:
                    connection.execute("BEGIN EXCLUSIVE")
                    connection.rollback()
                entered.set()
                return not worker.stop_event.wait(6) and not should_stop()

        from threading import Thread
        self_path = self.path
        worker.worker = Thread(target=worker.run, args=(Publisher(),), daemon=True)
        worker.worker.start()
        try:
            self.assertTrue(entered.wait(3))
        finally:
            worker.stop(wait=True)
        self.assertFalse(worker.worker.is_alive())

    def test_publisher_requires_valid_certificates_and_tls12(self):
        publisher = MenuPublisher(MenuTarget("example/example", "production-pages", "https://example.com/"),
                                  lambda: None)
        from urllib.request import HTTPSHandler
        handler = next(item for item in publisher.opener.handlers if isinstance(item, HTTPSHandler))
        self.assertEqual(handler._context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(handler._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(handler._context.check_hostname)
