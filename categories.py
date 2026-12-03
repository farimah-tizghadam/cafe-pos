"""Stable category IDs and atomic reassignment for the local product catalog."""
from contextlib import closing, contextmanager
import unicodedata

from database import connect

OTHER = "سایر"


def name_key(name):
    value = unicodedata.normalize("NFKC", name).translate(str.maketrans("يىك\u200c", "ییک "))
    return " ".join("".join(c for c in value.casefold() if unicodedata.category(c) != "Cf").split())


def validate_name(name):
    name = " ".join(name.split())
    if not name_key(name) or len(name) > 100 or any(unicodedata.category(c) == "Cc" for c in name):
        raise ValueError("نام دسته‌بندی باید بین ۱ تا ۱۰۰ نویسه باشد.")
    return name


def migrate_categories(connection):
    from website_content import original_content, read_content
    defaults = original_content()
    content, _ = read_content(connection)
    fields = content or {}
    connection.execute("""CREATE TABLE categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,
        description TEXT NOT NULL DEFAULT '',
        position INTEGER NOT NULL,
        active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1))
    )""")
    connection.execute("ALTER TABLE products ADD COLUMN category_id INTEGER REFERENCES categories(id)")
    connection.execute("CREATE INDEX products_category_id ON products(category_id)")
    # Known names provide the original display order. Custom and inactive legacy
    # product categories are added in the order they were first used.
    keys = [key.partition(":")[2] for key in defaults if key.startswith("categoryTitle:")]
    keys.extend(row[0] for row in connection.execute("SELECT category FROM products ORDER BY id"))
    ids = {}
    taken = set()
    def legacy_name(value):
        return value.strip() if value and name_key(value) else OTHER

    reserved = {name_key(legacy_name(value)) for value in keys}
    for legacy in keys:
        legacy = legacy_name(legacy)
        key = name_key(legacy)
        if key in ids:
            continue
        label = " ".join((fields.get(f"categoryTitle:{legacy}") or legacy).split())
        label = label[:100] or OTHER
        normalized = name_key(label)
        if normalized in taken or (normalized != key and normalized in reserved):
            label = legacy[:100]
            normalized = name_key(label)
        # Long legacy names can share the same first 100 characters.
        suffix = 2
        while normalized in taken:
            postfix = f" ({suffix})"
            label = legacy[:100-len(postfix)] + postfix
            normalized = name_key(label)
            suffix += 1
        description = fields.get(f"categoryText:{legacy}", defaults.get(f"categoryText:{legacy}", ""))
        ids[key] = connection.execute(
            "INSERT INTO categories(name,name_key,description,position) VALUES (?,?,?,?)",
            (label, normalized, description, len(ids)),
        ).lastrowid
        taken.add(normalized)
    assignments = [(ids[name_key(legacy_name(legacy))], product) for product, legacy in
                   connection.execute("SELECT id, category FROM products")]
    connection.executemany("UPDATE products SET category_id=? WHERE id=?", assignments)
    # Enforce assignments for current writes without rebuilding the products table
    # and risking foreign-key references from historical orders.
    connection.execute("""CREATE TRIGGER products_require_category_insert
        BEFORE INSERT ON products WHEN NEW.category_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Missing category'); END""")
    connection.execute("""CREATE TRIGGER products_require_category_update
        BEFORE UPDATE OF category_id ON products WHEN NEW.category_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Missing category'); END""")


def list_categories(connection=None):
    if connection is None:
        with closing(connect()) as db:
            return list_categories(db)
    return connection.execute(
        "SELECT id, name, description, position, active FROM categories ORDER BY position, id"
    ).fetchall()


def resolve_category(connection, category):
    if category is None:
        row = connection.execute("SELECT id,name FROM categories WHERE active=1 ORDER BY name_key<>'سایر',position,id LIMIT 1").fetchone()
    elif isinstance(category, int):
        row = connection.execute("SELECT id,name FROM categories WHERE id=? AND active=1",
                                 (category,)).fetchone()
    else:
        row = connection.execute("SELECT id,name FROM categories WHERE name_key=? AND active=1",
                                 (name_key(category),)).fetchone()
    if row is None:
        raise ValueError("یک دسته‌بندی فعال انتخاب کنید.")
    return row


@contextmanager
def write_categories():
    with closing(connect()) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        yield connection


def save_category(name, description, category_id=None):
    from website_content import public_text
    name = validate_name(name)
    description = public_text(description, 1000)
    key = name_key(name)
    with write_categories() as connection:
        duplicate = connection.execute("SELECT id FROM categories WHERE name_key=?", (key,)).fetchone()
        if duplicate and duplicate[0] != category_id:
            raise ValueError("این نام دسته‌بندی قبلاً ثبت شده است.")
        if category_id is None:
            return connection.execute("""INSERT INTO categories(name,name_key,description,position)
                VALUES (?,?,?,(SELECT COALESCE(MAX(position),-1)+1 FROM categories))""",
                (name, key, description)).lastrowid
        connection.execute("UPDATE categories SET name=?,name_key=?,description=? WHERE id=?",
                           (name, key, description, category_id))
        connection.execute("UPDATE products SET category=? WHERE category_id=?", (name, category_id))
        return category_id


def category_product_count(category_id):
    with closing(connect()) as connection:
        return connection.execute("SELECT count(*) FROM products WHERE category_id=?",
                                  (category_id,)).fetchone()[0]


def set_category_active(category_id, active):
    with write_categories() as connection:
        connection.execute("UPDATE categories SET active=? WHERE id=?", (int(active), category_id))


def move_category(category_id, offset):
    with write_categories() as connection:
        order = [row[0] for row in list_categories(connection)]
        index = order.index(category_id)
        target = index + offset
        if 0 <= target < len(order):
            order[index], order[target] = order[target], order[index]
            connection.executemany("UPDATE categories SET position=? WHERE id=?", enumerate(order))


def delete_category(category_id, replacement=None):
    with write_categories() as connection:
        assigned = connection.execute("SELECT 1 FROM products WHERE category_id=? LIMIT 1",
                                      (category_id,)).fetchone()
        if assigned:
            if replacement is None or replacement == category_id:
                raise ValueError("برای همهٔ محصولات این دسته، یک دستهٔ جایگزین انتخاب کنید.")
            target, name = resolve_category(connection, replacement)
            connection.execute("UPDATE products SET category_id=?, category=? WHERE category_id=?",
                               (target, name, category_id))
        connection.execute("DELETE FROM categories WHERE id=?", (category_id,))
