"""Validate the disposable database produced by the installed Windows app."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys


database = Path(sys.argv[1])
stage = sys.argv[2]
assert database.is_file(), database

with closing(sqlite3.connect(database)) as connection, connection:
    assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    if stage == "fresh":
        for table in ("products", "orders", "order_items", "refunds", "cafe_tables",
                      "table_bills", "cashier_sessions", "product_photos", "website_content",
                      "website_images", "website_product_copy"):
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (0,), table
        assert connection.execute("SELECT address, phone FROM cafe_settings").fetchall() == [("", "")]
        with closing(sqlite3.connect(database.with_name("test backup.db"))) as backup:
            connection.backup(backup)
            with backup:
                backup.execute("UPDATE cafe_settings SET cafe_name = 'Restore smoke marker'")
    else:
        assert connection.execute("SELECT cafe_name FROM cafe_settings").fetchall() == [
            ("Restore smoke marker",)
        ]
        assert database.with_name("test backup.db").is_file()
