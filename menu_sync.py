import json
import logging
import re
from dataclasses import dataclass
from time import monotonic
from contextlib import closing
from queue import Empty, SimpleQueue
from threading import Event, Thread
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from database import connect, get_database_path


WAITING_FOR_PASSWORD = "برای همگام‌سازی، رمز حساب انتشار را وارد کنید."
SYNCED = "منوی آنلاین به‌روز است"


@dataclass(frozen=True)
class MenuConfig:
    public_url: str
    supabase_url: str
    publishable_key: str
    publisher_email: str


class MissingPassword(Exception):
    pass


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_menu_config():
    path = get_database_path().with_name("menu-sync.json")
    if not path.exists():
        return None
    settings = json.loads(path.read_text(encoding="utf-8-sig"))
    public_url = settings["public_url"].strip()
    parts = urlsplit(public_url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or parts.port not in (None, 443)
    ):
        raise ValueError("آدرس عمومی منو باید یک نشانی HTTPS باشد.")

    supabase_url = settings["supabase_url"].strip().rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", supabase_url):
        raise ValueError("آدرس پروژه Supabase نامعتبر است.")
    key = settings["publishable_key"].strip()
    if not re.fullmatch(r"sb_publishable_[a-zA-Z0-9_-]+", key):
        raise ValueError("کلید عمومی Supabase نامعتبر است.")
    email = settings["publisher_email"].strip()
    if "@" not in email or any(char.isspace() for char in email):
        raise ValueError("ایمیل حساب انتشار نامعتبر است.")
    return MenuConfig(public_url, supabase_url, key, email)


def credential_vault():
    # Explicitly use Windows Credential Manager for the Windows POS installer.
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()


def credential_service(config):
    return "CafePOS digital menu " + config.supabase_url


class MenuPublisher:
    def __init__(self, config, read_password):
        self.config = config
        self.read_password = read_password
        self.opener = build_opener(RejectRedirects())
        self.last_published = None
        self.uploaded_photos = set()
        self.access_token = None
        self.token_expiry = 0

    def request(self, method, path, *, data=None, headers=None, authenticated=True):
        request_headers = {"apikey": self.config.publishable_key, **(headers or {})}
        if authenticated:
            self.authenticate()
            request_headers["Authorization"] = "Bearer " + self.access_token

        request = Request(
            self.config.supabase_url + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=10) as response:
                return response.read()
        except HTTPError as error:
            if authenticated and error.code == 401:
                self.access_token = None
            raise

    def authenticate(self):
        if self.access_token and monotonic() < self.token_expiry:
            return
        password = self.read_password()
        if not password:
            raise MissingPassword()
        data = json.dumps({"email": self.config.publisher_email, "password": password})
        session = json.loads(self.request(
            "POST", "/auth/v1/token?grant_type=password", data=data.encode(),
            headers={"Content-Type": "application/json"}, authenticated=False,
        ))
        self.access_token = session["access_token"]
        self.token_expiry = monotonic() + max(0, int(session["expires_in"]) - 60)

    def upload_photo(self, digest, data):
        path = "/cafe-menu-photos/" + digest + ".jpg"
        try:
            self.request("POST", "/storage/v1/object" + path, data=data, headers={
                "Content-Type": "image/jpeg",
                "Cache-Control": "max-age=31536000",
                "x-upsert": "false",
            })
        except HTTPError as error:
            if error.code not in (400, 409):
                raise
            with error:
                try:
                    detail = json.load(error)
                except ValueError:
                    raise error
                if (detail.get("error") not in ("Duplicate", "Resource already exists", "The resource already exists")
                        and detail.get("code") not in ("Duplicate", "ResourceAlreadyExists")):
                    raise error
            # A previous attempt or POS restart can encounter an immutable JPEG.
            self.request("HEAD", "/storage/v1/object/public" + path, authenticated=False)

    def publish(self, on_pending, should_stop=lambda: False):
        with closing(connect()) as connection:
            connection.execute("BEGIN")
            rows = connection.execute("""
                SELECT p.id, p.name, p.price, p.category, photo.digest
                FROM products AS p
                LEFT JOIN product_photos AS photo ON photo.product_id = p.id
                WHERE p.is_active = 1
                ORDER BY p.id
            """).fetchall()
            if rows == self.last_published:
                return False

            photos = {}
            products = []
            for product_id, name, price, category, digest in rows:
                products.append({
                    "id": product_id,
                    "name": name,
                    "price": price,
                    "category": category or "سایر",
                    "available": True,
                    "photo": digest,
                })
                if digest and digest not in self.uploaded_photos and digest not in photos:
                    photos[digest] = connection.execute(
                        "SELECT jpeg FROM product_photos WHERE product_id = ?", (product_id,)
                    ).fetchone()[0]

        on_pending()
        for digest, data in photos.items():
            if should_stop():
                return False
            self.upload_photo(digest, data)
            self.uploaded_photos.add(digest)

        if should_stop():
            return False
        snapshot = json.dumps({"id": 1, "products": products}, ensure_ascii=False).encode("utf-8")
        self.request("POST", "/rest/v1/cafe_menu?on_conflict=id", data=snapshot, headers={
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        })
        self.last_published = rows
        return True


class MenuSync:
    def __init__(self):
        self.url = None
        self.status = "همگام‌سازی منو تنظیم نشده است"
        self.updates = SimpleQueue()
        self.stop_event = Event()
        self.wake_event = Event()
        self.config = None
        try:
            self.config = load_menu_config()
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            self.status = "تنظیمات همگام‌سازی منو نامعتبر است"
            return
        if self.config is not None:
            self.url = self.config.public_url
            self.status = "در انتظار انتشار منو"
            self.publisher = MenuPublisher(self.config, self.read_password)
            Thread(target=self.run, args=(self.publisher,), daemon=True).start()

    def read_password(self):
        return credential_vault().get_password(
            credential_service(self.config), self.config.publisher_email
        )

    def save_password(self, password):
        credential_vault().set_password(
            credential_service(self.config), self.config.publisher_email, password
        )
        self.wake_event.set()

    def run(self, publisher):
        retry_delay = 5
        while not self.stop_event.is_set():
            if self.wake_event.is_set():
                self.wake_event.clear()
                publisher.access_token = None
                publisher.last_published = None
            try:
                if publisher.publish(
                    lambda: self.updates.put("در حال انتشار منو…"),
                    self.stop_event.is_set,
                ):
                    self.updates.put(SYNCED)
                retry_delay = 5
            except MissingPassword:
                self.updates.put(WAITING_FOR_PASSWORD)
                retry_delay = 30
            except Exception as error:
                logging.debug("Menu sync failed (%s)", type(error).__name__)
                if isinstance(error, HTTPError) and error.code in (400, 401, 403):
                    self.updates.put("انتشار ناموفق؛ تنظیمات یا دسترسی حساب انتشار را بررسی کنید.")
                else:
                    self.updates.put("تغییرات محلی محفوظ است؛ تلاش دوباره برای انتشار")
                retry_delay = min(retry_delay * 2, 60)
            self.wake_event.wait(retry_delay)

    def get_status(self):
        while True:
            try:
                self.status = self.updates.get_nowait()
            except Empty:
                return self.status

    def stop(self):
        self.stop_event.set()
        self.wake_event.set()
