# CafePOS

For the standalone installer, see the [Windows installation, backup and build guide](packaging/windows/README.md). The source-development instructions below use a different data location from the installer.

CafePOS is the software brand. Each café runs its own installation folder,
with its own local `cafe.db`, products, receipts, and publishing settings.
Publishing ships disabled. Wait for GitHub Support's formal confirmation before
enabling Pages or publishing the café's live catalog.

## Modern sales screen · Windows review

Use this branch in a fresh writable folder with a disposable test database.
Leave the live installation and its database where they are. Launch the main
screen with these PowerShell commands (Python 3.10+ with Tcl/Tk):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gui.py
```

Keep `menu-production.json` absent throughout the visual review so GitHub
publishing stays disabled. Add fictional products in **مدیریت محصولات**.
Product photos are loaded from the existing local SQLite photo records using
Pillow. Products without stored photos show a cup placeholder.

The sidebar shows **CafePOS** and the café name from **تنظیمات کافه**.
That same settings window still controls the café name, address, phone and
paper width on receipts. To use an optional café logo, put a PNG named
`cafe-logo.png` alongside that installation's database and restart the app.
The software shows the cup mark when the PNG is absent or unreadable.
The app theme remains shared across installations.

Only the main sales screen uses the new CustomTkinter layout. Use **حالت تیره**
at the bottom of the right sidebar to change the appearance of that screen.
The sidebar, product grid and cart scroll independently. The other windows
retain their existing Tkinter layouts. Use the product search, category filters,
and the +, − and bin controls to test the cart. The main window supports a
minimum logical size of 880 × 560.

Screenshots were captured from the running application on Linux with fictional
catalog and cart data. Windows scaling, physical touch behavior and printer
output still need an on-device check.

- [Light · 1440 × 900](docs/screenshots/sales-light-1440x900.png)
- [Light · 1024 × 680](docs/screenshots/sales-light-1024x680.png)
- [Dark · 1440 × 900](docs/screenshots/sales-dark-1440x900.png)

Vazirmatn Regular and Bold are bundled from
[release v33.003](https://github.com/rastikerdar/vazirmatn/releases/tag/v33.003)
under the [SIL Open Font License 1.1](assets/fonts/OFL.txt). The app registers
the font privately on Windows and attempts in-process registration on Linux
with Fontconfig. If Tk cannot use it, the sales screen selects an installed
fallback (Tahoma, Segoe UI, Noto Sans Arabic, DejaVu Sans, or Tk's default).

### If the main window does not appear on Windows

Run the entry point with startup diagnostics enabled:

```powershell
$env:CAFEPOS_STARTUP_DEBUG = '1'
.\.venv\Scripts\python.exe gui.py
```

The console reports database readiness, Python/Tk/CustomTkinter versions, the
font selected, Tk scaling, requested geometry and window mapping state.
A healthy startup reports `Window mapped` and `mapped=1` on the first
event-loop check. The diagnostics omit credentials and menu contents.

CustomTkinter 5.2.2's Windows first-show code remembers an explicit early
`withdraw()`. The prior startup could reach the event loop with a withdrawn
main window after the title-bar refresh. CafePOS now checks the database
before creating the main root and lets CustomTkinter display it normally.

## Install on Windows with publishing disabled

1. Close all CafePOS windows, command-line sessions, and restore tools. Keep the
   existing application folder, database, and an independent backup. Only one
   installation should be used for live sales after cutover.
2. Extract the production development ZIP to a new writable directory, such as
   `Documents\CafePOS-Production`. Keep the live database on a local disk.
   Open PowerShell in the new directory. Use Python 3.10 or later with Tcl/Tk.

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Make a verified SQLite copy of the old database into the new folder. Use the
   actual path to the old database. The command refuses to overwrite a file.

   ```powershell
   .\.venv\Scripts\python.exe database_copy.py 'C:\Path\To\OldCafePOS\cafe.db' .\cafe.db
   .\.venv\Scripts\python.exe gui.py
   ```

4. On first launch with an unversioned existing database, CafePOS makes a
   validated backup under `database_backups\cafe_before_migration_*.db` before
   changing the schema. It then runs the migrations in one SQLite transaction.
   A failed backup stops startup before any migration. A failed migration rolls
   back. Café settings, product and photo records, sales, table bills, refunds,
   and receipt history stay in the database.
5. Compare products, active and inactive items, receipts, open tables, and recent
   totals with the previous installation. Check printing and backups on the
   café computer before accepting new transactions. Never upload the database
   or backup folder.

For an older database whose photos existed only as file paths, the paths remain
in SQLite. Choose those photos again in the product editor to publish them.
Photos already stored in SQLite can publish from the existing photo data.
For databases which did not store historic product names, the migration
preserves the name available at migration time. Earlier discarded names cannot
be reconstructed.

## Rollback

- Before accepting any new sales, close the new POS and reopen the previous
  installation using its untouched database. Keep both copies until you've
  checked the result.
- After accepting new sales, close the new POS and take a verified copy of its
  **current** database to a new filename. Keep this copy and the automatic
  pre-migration backup. Test the previous POS against a separate copy of the
  **current** database before switching. Confirm products, receipt history,
  refunds, and totals. If that version cannot use the newer copy, keep the
  current database and arrange to reconcile newer transactions before switching.
  Reopening a pre-migration snapshot for sales discards everything entered
  after that snapshot from the active copy.
- To recreate the exact pre-migration checkpoint for inspection, copy the
  automatic backup into a fresh rollback folder where `cafe.db` does not exist:

  ```powershell
  .\.venv\Scripts\python.exe database_copy.py '.\database_backups\cafe_before_migration_TIMESTAMP.db' 'C:\Path\To\Rollback\cafe.db'
  ```

## Configure a café menu only after approval

Use a separate writable folder and menu repository for each café. The UI needs
no code changes to identify a new business. Keep each installation's SQLite
database and backups separate. Copy the example settings only when preparing
that café's website. In a visual review, leave `menu-production.json` absent.

1. Deploy the matching menu build from a dedicated GitHub branch ending in
   `-pages`. Verify that the public site serves `/catalog/menu.json` (relative
   to its Pages URL). Each repository should host only that café's public menu.
2. As the repository owner, create an expiring
   [fine-grained GitHub token](https://github.com/settings/personal-access-tokens/new).
   Select only that café's repository and grant **Contents: Read and write**.
   The app needs no workflow, Pages administration, or account-level permissions.
3. Close CafePOS. Copy `menu-production.example.json` to
   `menu-production.json` in the café's installation folder. Enter the
   café's `repository` (owner/name), publishing `branch`, and matching
   GitHub Pages `public_url`. The example ships with
   `enable_publishing: false`. Set it to `true` only when the café has
   approved the public catalog and is ready to publish. Custom domains are
   outside this release's URL validation. The earlier single-flag configuration
   does not enable publishing here.
4. Reopen CafePOS. In **منوی آنلاین → تنظیم توکن GitHub**, enter that café's
   token. Windows Credential Manager keeps it separate from SQLite and JSON.
   The credential belongs to the local database path and menu target. If you
   move the installation or change targets, enter the appropriate token again.
5. **در GitHub ذخیره شد؛ در انتظار انتشار سایت** means the catalog is
   committed and Pages is still pending. Wait for **منوی آنلاین در سایت به‌روز است**
   before saving and testing the QR from **منوی آنلاین → ذخیره کد QR**.

CafePOS starts and saves sales offline. It spaces catalog commits by at least
six minutes and checks Pages separately. Changes wait in SQLite until the POS
is open with a working GitHub connection. Customers can see the last deployed
menu even when the POS is off. Use one publishing installation. Closing the app
and removing `menu-production.json` disables publishing on the next launch.
It does not delete the last deployed menu. Product photos and catalogs can remain
in the public Git history. The publisher sends only public product fields and
compressed photo variants, with no sales, receipts, database files, or tokens.

Run regression tests with `python -m unittest discover -s tests -v`.

## Extension boundaries

The sales view renders local data through the existing POS controller. The
menu target and GitHub transport are separate from checkout and SQLite sales.
Deploy one installation per café. The app has no cross-café switcher or
central database. Online ordering, table-specific QR codes, chatbots, and
licensing are outside this version.
