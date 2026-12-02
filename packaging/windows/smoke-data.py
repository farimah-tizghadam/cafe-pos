"""Validate the disposable database produced by the installed Windows app."""
from contextlib import closing
from pathlib import Path
import json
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
                backup.execute("INSERT INTO website_content VALUES (1, ?)",
                               (json.dumps({"name": "Restore public content marker"}),))
                image = Path(__file__).resolve().parents[2] / "assets" / "website" / "logo.webp"
                backup.execute("INSERT INTO website_images VALUES ('logo', ?)", (image.read_bytes(),))
    else:
        assert connection.execute("SELECT cafe_name FROM cafe_settings").fetchall() == [
            ("Restore smoke marker",)
        ]
        assert connection.execute("SELECT settings FROM website_content").fetchone() == (
            json.dumps({"name": "Restore public content marker"}),)
        image = Path(__file__).resolve().parents[2] / "assets" / "website" / "logo.webp"
        assert connection.execute("SELECT webp FROM website_images WHERE slot='logo'").fetchone() == (
            image.read_bytes(),)
        assert database.with_name("test backup.db").is_file()
