import base64
import json
import logging
import re
import ssl
from contextlib import closing
from datetime import datetime
from hashlib import sha1, sha256
from io import BytesIO
from queue import Empty, SimpleQueue
from threading import Event, Thread, current_thread
from time import monotonic, time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from PIL import Image

from database import connect, get_database_path
from categories import list_categories
from menu_target import load_menu_target
from website_content import IMAGE_FIELDS, read_content, validate_content


MANIFEST = "catalog/menu.json"
CATEGORY_CAPABILITY = "catalog/categories-v1.txt"
SYNCED = "منوی آنلاین در سایت به‌روز است."
PENDING_DEPLOY = "در GitHub ذخیره شد؛ در انتظار انتشار سایت."
RETRYING = "تغییرات محلی محفوظ است؛ تلاش دوباره برای ارسال."
CREDENTIAL_ACCOUNT = "publisher"
COMMIT_MESSAGE = "Update CafePOS public menu"
PUBLISH_INTERVAL = 360


class MissingToken(Exception):
    pass


class CatalogError(Exception):
    pass


class PublicationDeferred(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def credential_vault():
    from keyring.backends.Windows import WinVaultKeyring
    return WinVaultKeyring()


def checked_token(token):
    if not re.fullmatch(r"github_pat_[A-Za-z0-9_]+", token):
        raise ValueError("توکن باید از نوع Fine-grained GitHub باشد.")
    return token


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def webp_photos(jpeg):
    with Image.open(BytesIO(jpeg)) as source:
        if source.width * source.height > 25_000_000:
            raise CatalogError("ابعاد عکس محصول بیش از حد بزرگ است.")
        image = source.convert("RGB")
    result = []
    for width, quality in ((640, 76), (384, 72)):
        resized = image.copy()
        resized.thumbnail((width, width), Image.Resampling.LANCZOS)
        output = BytesIO()
        resized.save(output, "WEBP", quality=quality, method=4)
        result.append(output.getvalue())
    return result


class LocalCatalog:
    def __init__(self):
        self.rows = None
        self.snapshot = None
        self.photos = {}

    def refresh(self):
        with closing(connect()) as connection:
            connection.execute("BEGIN")
            rows = connection.execute("""
                SELECT p.id, p.name, p.price, c.name, photo.digest, copy.description, c.id
                FROM products AS p JOIN categories AS c ON c.id=p.category_id
                LEFT JOIN product_photos AS photo ON photo.product_id = p.id
                LEFT JOIN website_product_copy AS copy ON copy.product_id = p.id
                WHERE p.is_active = 1 AND c.active = 1
                ORDER BY p.id
            """).fetchall()
            settings, website_images = read_content(connection)
            categories = list_categories(connection)
            snapshot_key = (rows, categories, settings, website_images)
            if snapshot_key == self.rows:
                return self.snapshot
            source_photos = {}
            for product_id, _, _, _, digest, _, _ in rows:
                if digest and digest not in self.photos and digest not in source_photos:
                    source_photos[digest] = connection.execute(
                        "SELECT jpeg FROM product_photos WHERE product_id = ?", (product_id,)
                    ).fetchone()[0]

        photos = {}
        files = {}
        products = []
        for product_id, name, price, category, digest, description, category_id in rows:
            if not (isinstance(name, str) and name.strip() and isinstance(price, int)
                    and 0 <= price <= 9_007_199_254_740_991):
                raise CatalogError("نام یا قیمت یکی از محصولات قابل انتشار نیست.")
            photo_name = None
            if digest:
                if digest not in photos:
                    photos[digest] = self.photos.get(digest) or webp_photos(source_photos[digest])
                large, small = photos[digest]
                photo_name = sha256(large + small).hexdigest()
                files[f"catalog/photos/{photo_name}.webp"] = large
                files[f"catalog/photos/{photo_name}-384.webp"] = small
            products.append({
                "id": product_id, "name": name, "price": price,
                "category": category.strip() if category and category.strip() else "سایر",
                "photo": photo_name,
                "categoryId": category_id,
            })
            if description:
                products[-1]["description"] = description
        manifest = {"schema": 1, "products": products, "categories": [
            {"id": key, "name": label, "description": description, "position": position, "active": bool(active)}
            for key, label, description, position, active in categories
        ]}
        if settings is not None:
            images = {}
            for slot, image in website_images.items():
                if slot in IMAGE_FIELDS:
                    digest = sha256(image).hexdigest()
                    files[f"catalog/photos/{digest}.webp"] = image
                    images[slot] = digest
            fields = {key: value for key, value in settings.items()
                      if not key.startswith(("categoryTitle:", "categoryText:"))}
            manifest["content"] = {"fields": validate_content(fields), "images": images}
        revision = sha256(canonical_json(manifest)).hexdigest()
        manifest["revision"] = revision
        files[MANIFEST] = canonical_json(manifest)
        if len(files[MANIFEST]) > 512 * 1024:
            raise CatalogError("حجم فهرست محصولات بیش از حد بزرگ است.")
        self.rows, self.photos, self.snapshot = snapshot_key, photos, (revision, files)
        return self.snapshot


class MenuPublisher:
    def __init__(self, target, token_reader):
        self.target = target
        self.token_reader = token_reader
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.opener = build_opener(HTTPSHandler(context=context), RejectRedirects())

    def request(self, method, url, *, token=None, data=None, headers=None):
        request_headers = {"User-Agent": "CafePOS-public-menu", **(headers or {})}
        if token:
            request_headers["Authorization"] = "Bearer " + token
            request_headers["Accept"] = "application/vnd.github+json"
            request_headers["X-GitHub-Api-Version"] = "2022-11-28"
        body = None
        if data is not None:
            request_headers["Content-Type"] = "application/json"
            body = canonical_json(data)
        request = Request(url, data=body, headers=request_headers, method=method)
        with self.opener.open(request, timeout=10) as response:
            return json.loads(response.read(2 * 1024 * 1024 + 1))

    def publish(self, files, should_stop=lambda: False):
        if MANIFEST not in files or any(path != MANIFEST and not re.fullmatch(
            r"catalog/photos/[a-f0-9]{64}(?:-384)?\.webp", path
        ) for path in files):
            raise CatalogError("مسیر انتشار منو نامعتبر است.")
        token = self.token_reader()
        if not token:
            raise MissingToken()

        def git(method, route, data=None):
            return self.request(method, self.target.api_url + "/git/" + route, token=token, data=data)

        head = git("GET", "ref/heads/" + self.target.branch)["object"]["sha"]
        base_commit = git("GET", "commits/" + head)
        base_tree = base_commit["tree"]["sha"]
        listing = git("GET", "trees/" + base_tree + "?recursive=1")
        if listing["truncated"]:
            raise CatalogError("فهرست فایل‌های مخزن کامل نیست.")
        remote = {entry["path"]: entry["sha"] for entry in listing["tree"] if entry["type"] == "blob"}
        if MANIFEST not in remote:
            raise CatalogError("سایت عمومی برای همگام‌سازی آماده نیست.")

        if CATEGORY_CAPABILITY not in remote:
            raise CatalogError("ابتدا نسخهٔ سازگار سایت برای دسته‌بندی‌ها را مستقر کنید.")

        changed = {}
        # Keep previous photo URLs valid for visitors who still have an older menu cached.
        for path, body in files.items():
            digest = sha1(f"blob {len(body)}\0".encode("ascii") + body).hexdigest()
            if remote.get(path) != digest:
                changed[path] = body
        if not changed:
            return True

        # Following a previous publisher commit, batch edits across restarts as well.
        if base_commit.get("message") == COMMIT_MESSAGE:
            date = datetime.fromisoformat(base_commit["committer"]["date"].replace("Z", "+00:00"))
            remaining = PUBLISH_INTERVAL - (time() - date.timestamp())
            if remaining > 0:
                raise PublicationDeferred(int(remaining) + 1)

        entries = []
        for path, body in changed.items():
            if should_stop():
                return False
            result = git("POST", "blobs", {
                "content": base64.b64encode(body).decode("ascii"), "encoding": "base64",
            })
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": result["sha"]})

        if should_stop():
            return False
        tree = git("POST", "trees", {"base_tree": base_tree, "tree": entries})["sha"]
        commit = git("POST", "commits", {
            "message": COMMIT_MESSAGE, "tree": tree, "parents": [head],
        })["sha"]
        if should_stop():
            return False
        git("PATCH", "refs/heads/" + self.target.branch, {"sha": commit, "force": False})
        return True

    def is_live(self, revision):
        # Pages requests never receive the GitHub credential.
        query = urlencode({"revision": revision, "check": int(time() // 15)})
        payload = self.request("GET", self.target.public_url + MANIFEST + "?" + query,
                               headers={"Cache-Control": "no-cache"})
        return payload.get("schema") == 1 and payload.get("revision") == revision


class MenuSync:
    def __init__(self):
        self.url = None
        self.status = "همگام‌سازی منوی آنلاین غیرفعال است."
        self.updates = SimpleQueue()
        self.stop_event = Event()
        self.wake_event = Event()
        self.credential_service = None
        self.worker = None
        try:
            path = get_database_path()
            target = load_menu_target(path)
        except (OSError, ValueError):
            self.status = "تنظیمات همگام‌سازی منوی آنلاین نامعتبر است."
            return
        if target is not None:
            self.credential_service = target.credential_service(path)
            self.url = target.public_url
            self.status = "در انتظار بررسی منوی آنلاین."
            self.worker = Thread(target=self.run, args=(MenuPublisher(target, self.read_token),), daemon=True)
            self.worker.start()

    def read_token(self):
        return credential_vault().get_password(self.credential_service, CREDENTIAL_ACCOUNT)

    def save_token(self, token):
        if not self.credential_service:
            raise ValueError("ابتدا همگام‌سازی منو را برای این نصب تنظیم کنید.")
        credential_vault().set_password(
            self.credential_service, CREDENTIAL_ACCOUNT, checked_token(token.strip())
        )
        self.wake_event.set()

    def run(self, publisher):
        catalog = LocalCatalog()
        pushed = live = None
        next_check = 0
        missing_since = 0
        delay = 5
        while not self.stop_event.is_set():
            if self.wake_event.is_set():
                self.wake_event.clear()
                pushed = live = None
            try:
                revision, files = catalog.refresh()
                if pushed != revision:
                    self.updates.put("در حال ارسال منوی آنلاین به GitHub…")
                    if not publisher.publish(files, self.stop_event.is_set):
                        break
                    pushed, live = revision, None
                    missing_since = monotonic()
                    next_check = 0
                    self.updates.put(PENDING_DEPLOY)
                if live != revision and monotonic() >= next_check:
                    next_check = monotonic() + 15
                    try:
                        if publisher.is_live(revision):
                            live = revision
                            self.updates.put(SYNCED)
                        elif monotonic() - missing_since > 600:
                            self.updates.put("ارسال شد؛ انتشار سایت طول کشیده است. GitHub Pages را بررسی کنید.")
                    except (URLError, OSError, ValueError) as error:
                        if isinstance(error, HTTPError):
                            error.close()
                        self.updates.put("ارسال شد؛ بررسی انتشار سایت ممکن نیست. تلاش دوباره ادامه دارد.")
                delay = 5
            except MissingToken:
                self.updates.put("برای همگام‌سازی، توکن GitHub را وارد کنید.")
                delay = 30
            except PublicationDeferred as deferred:
                self.updates.put("تغییرات محلی محفوظ است؛ در انتظار نوبت انتشار بعدی.")
                delay = deferred.seconds
            except CatalogError as error:
                self.updates.put(str(error))
                delay = 60
            except Exception as error:
                logging.debug("Menu sync failed (%s)", type(error).__name__)
                delay = min(delay * 2, 60)
                if isinstance(error, HTTPError):
                    retry_after = error.headers.get("Retry-After", "")
                    reset = error.headers.get("X-RateLimit-Reset", "")
                    if retry_after.isdecimal():
                        delay = max(delay, int(retry_after))
                    elif error.headers.get("X-RateLimit-Remaining") == "0" and reset.isdecimal():
                        delay = max(delay, int(reset) - int(time()) + 1)
                    if error.code in (401, 403, 404, 451) and delay <= 60:
                        self.updates.put("دسترسی انتشار برقرار نیست؛ توکن و دسترسی GitHub را بررسی کنید.")
                    else:
                        self.updates.put(RETRYING)
                    error.close()
                else:
                    self.updates.put(RETRYING)
            self.wake_event.wait(delay)

    def get_status(self):
        while True:
            try:
                self.status = self.updates.get_nowait()
            except Empty:
                return self.status

    def stop(self, *, wait=False):
        self.stop_event.set()
        self.wake_event.set()
        if wait and self.worker and self.worker is not current_thread():
            self.worker.join(timeout=12)
