# CafePOS · GitHub-only menu preview

This development branch publishes sample menu changes to:
https://cafemasir.github.io/menu-preview/

The app is pinned to `cafemasir/menu-preview` and its `preview-pages` branch.
The test website is public. Use fictional products, prices, and photos in a
separate test installation throughout this pilot.

## Windows setup

1. Download the **github-menu-sync-preview** branch of CafePOS. Extract it to a
   new writable folder such as `Documents\CafePOS-GitHub-Preview`. Leave your
   existing POS installation and its database in place. Do not copy its database,
   backups, or previous cloud configuration into the preview folder.
2. Open PowerShell in the new folder. Install Python 3.10 or later with Tcl/Tk
   support. Create an isolated environment and install the dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. While signed into GitHub as the `cafemasir` repository owner, create an expiring
   [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new).
   Set **Resource owner** to `cafemasir`, **Repository access** to **Only select
   repositories**, select **menu-preview**, then grant **Contents: Read and write**.
   GitHub adds read access to Metadata automatically. The app does not need
   workflow, Pages administration, or account-wide permissions. Use the owner
   account because GitHub limits fine-grained tokens for repository collaborators.
4. Enable publishing explicitly in the test folder and start the app:

   ```powershell
   Copy-Item menu-preview.example.json menu-preview.json
   .\.venv\Scripts\python.exe gui.py
   ```

   CafePOS creates a fresh `cafe.db` there. Add a few fictional products and
   photos before entering a token. An empty active catalog publishes an empty
   menu. The preview's sample data is replaceable.
5. Open **منوی آنلاین → تنظیم توکن GitHub**. Paste the token in the masked
   dialog. CafePOS saves it in Windows Credential Manager under the current
   Windows account. Clear the clipboard after pasting. When the token expires,
   replace it in the same dialog. Keep it out of chat, JSON, and Git.
6. Wait for **منوی آزمایشی در سایت به‌روز است**. Open the preview on your
   phone. Test by disconnecting the POS, changing a fictional product's name,
   category, price or photo, and reconnecting with CafePOS running. Confirm the
   old menu stays visible until Pages serves the new revision. Then deactivate
   a sample product and confirm it disappears after the next publication.

## What the status means

- **تغییرات محلی محفوظ است** — SQLite has saved the edit and the publisher
  is waiting for connectivity, retry, or the next publishing window.
- **در GitHub ذخیره شد؛ در انتظار انتشار سایت** — a complete catalog is in
  GitHub. Public Pages deployment is still pending.
- **منوی آزمایشی در سایت به‌روز است** — the app read the current revision
  from public Pages.

The worker coalesces edits and spaces its commits by six minutes to respect the
GitHub Pages branch publishing limits. Pages can take additional minutes to
serve a new revision. The last deployed menu remains visible when the POS is
off. The worker runs while CafePOS is open and recovers the desired catalog
from SQLite after restart. Use one publishing POS instance for this preview.

The only payload is the active public catalog (product ID, name, price, category
and photo reference) with two compressed WebP sizes per image. Inventory status
is represented by omission when products are deactivated. Sales, receipts,
cashier data, the database itself, and credentials are never included in the
publishing payload. The app keeps previous photo URLs available for visitors
with cached pages. Public sample catalogs and photos can remain in Git history.

To suspend publishing, close the test app, remove `menu-preview.json`, and
reopen it. The test database is retained. Revoke an unused GitHub token from
GitHub settings. Windows printing remains part of the original POS.

## Local regression tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
