"""Read-only network diagnostics using the packaged publisher runtime."""
import json
from pathlib import Path
import platform
import ssl
import sqlite3
from uuid import uuid4

from menu_sync import MenuPublisher
from menu_target import MenuTarget


def run(output):
    target = MenuTarget("cafemasir/cafemasir.github.io", "production-pages", "https://cafemasir.github.io/")
    publisher = MenuPublisher(target, lambda: None)
    import tkinter
    result = {
        "windows": platform.platform(),
        "python": platform.python_version(),
        "openssl": ssl.OPENSSL_VERSION,
        "sqlite": sqlite3.sqlite_version,
        "tk": str(tkinter.Tcl().call("info", "patchlevel")),
    }
    from menu_sync import credential_vault
    import win32print
    import win32ui
    from PIL import features

    result["printing_modules"] = "ok" if win32print.EnumPrinters and win32ui.CreateDC else "failed"
    result["webp"] = features.check("webp")
    service = "CafePOS compatibility probe " + uuid4().hex
    vault = credential_vault()
    try:
        vault.set_password(service, "probe", "non-secret self-test value")
        try:
            result["credential_manager"] = ("ok" if vault.get_password(service, "probe") ==
                                            "non-secret self-test value" else "failed")
        finally:
            vault.delete_password(service, "probe")
    except Exception as error:
        result["credential_manager"] = type(error).__name__

    urls = {
        "github_api": ("https://api.github.com/repos/cafemasir/cafemasir.github.io/git/ref/heads/production-pages",
                       lambda body: body.get("ref") == "refs/heads/production-pages"),
        "pages_catalog": (target.public_url + "catalog/menu.json", lambda body: body.get("schema") == 1),
    }
    for key, (url, validate) in urls.items():
        try:
            result[key] = "ok" if validate(publisher.request("GET", url, headers={
                "X-GitHub-Api-Version": "2022-11-28",
            })) else "Unexpected response"
        except (OSError, ValueError) as error:
            result[key] = f"{type(error).__name__}: {error}"
            if hasattr(error, "close"):
                error.close()
    Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    checks = (*urls, "credential_manager", "printing_modules")
    return 0 if result["webp"] and all(result[key] == "ok" for key in checks) else 1
