"""Per-installation GitHub Pages settings. Credentials are stored separately."""
import json
import os
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

CONFIG_NAME = "menu-production.json"
OWNER = r"[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?"
REPO = r"[a-z0-9_][a-z0-9_.-]{0,99}"


@dataclass(frozen=True)
class MenuTarget:
    repository: str
    branch: str
    public_url: str

    @property
    def api_url(self):
        return "https://api.github.com/repos/" + self.repository

    def credential_service(self, database_path):
        parts = (os.path.normcase(str(Path(database_path).resolve())),
                 self.repository, self.branch, self.public_url)
        identifier = sha256("\0".join(parts).encode("utf-8")).hexdigest()
        return "CafePOS menu " + identifier


def load_menu_target(database_path):
    path = Path(database_path).with_name(CONFIG_NAME)
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None

    if settings == {"enable_publishing": False}:
        return None
    if not isinstance(settings, dict) or set(settings) != {
        "enable_publishing", "repository", "branch", "public_url"
    }:
        raise ValueError("Invalid menu settings")
    if settings["enable_publishing"] is False:
        return None
    if settings["enable_publishing"] is not True or not all(
        isinstance(settings[key], str) for key in ("repository", "branch", "public_url")
    ):
        raise ValueError("Invalid menu settings")

    repository = settings["repository"]
    branch = settings["branch"]
    if (not re.fullmatch(f"{OWNER}/{REPO}", repository, flags=re.IGNORECASE | re.ASCII)
            or repository.lower().endswith((".git", "."))):
        raise ValueError("Invalid GitHub repository")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}-pages", branch):
        raise ValueError("Choose a dedicated publishing branch ending in -pages")

    owner, repo = repository.split("/")
    owner = owner.lower()
    prefix = "" if repo.lower() == owner + ".github.io" else repo + "/"
    expected_url = f"https://{owner}.github.io/{prefix}"
    if settings["public_url"].rstrip("/") + "/" != expected_url:
        raise ValueError("The GitHub Pages URL must match the configured repository")

    return MenuTarget(f"{owner}/{repo}", branch, expected_url)
