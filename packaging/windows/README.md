# CafePOS 1.1.3 for Windows

## First installation

1. Download and run `CafePOS-1.1.3-Setup.exe` on Windows 10 or 11 x64. Run it from the Windows account that will operate the till.
2. Keep the default location and leave the desktop shortcut selected if you want one. Open CafePOS from the Start menu or desktop. Setup includes Python and the app dependencies.
3. Open **تنظیمات کافه** and enter the café’s name, address, phone and receipt paper width. Add your own products, photos and tables. The first launch creates an empty database with neutral settings.
4. Select the receipt printer through your existing Windows printer setup and verify a test receipt before opening the till. Online menu publishing starts disabled. Keep it disabled until the business’s GitHub Pages destination and Windows Credential Manager entry are explicitly configured.

## Data, backup and restore

- Open `%LOCALAPPDATA%\CafePOS` in File Explorer to find the active database, local exports, optional settings and branding, legacy image folder and automatic migration backups. Current product photos are included in the SQLite backup. The same Windows user's installations share this folder. Use a separate Windows user for an independent café or test installation.
- Use CafePOS’s backup command to save a SQLite backup to a restricted external location. Before an update, also close CafePOS and copy the entire data folder to secure storage. This captures optional branding and configuration as well as local exports. Windows Credential Manager entries are managed separately and are not included.
- To restore, close the active shift, clear the cart, then use the app’s restore command to select a known-good database backup. Wait for the result dialog before reopening CafePOS. The restore tool first saves the previous database with a `cafe_before_restore_` filename. Restore optional branding/configuration separately from your folder backup.
- Standard uninstallation leaves the data folder and any Windows Credential Manager entries in place.

## Updates and uninstallation

1. Before updating, make a backup and close CafePOS and the restore tool.
2. Run the new installer under the same Windows user and accept the existing installation directory. The installer updates program files and shortcuts. Open CafePOS and verify the café settings and latest sales before resuming service.
3. For rollback after an incompatible future database upgrade, close the app, reinstall the previous installer and restore the matching pre-update backup before using the app. Keep a copy of any post-update records before rollback.
4. To uninstall, use **Settings → Apps → Installed apps → CafePOS → Uninstall**. Afterward, the original Windows user can reinstall and reopen the same data. Keep a separate backup before retiring a machine.

## Upgrade from 1.0, 1.1.0 or 1.1.1

- If the active database is already in `%LOCALAPPDATA%\CafePOS`, back it up and install 1.1.3 under the same Windows account. The update uses the existing database and adds category IDs after creating a database backup and preserves Gregorian timestamps. Reports and receipts display Solar Hijri dates.
- If the older app stores `cafe.db` beside its program files, first make a backup from that app and close it. Install 1.1.3, then restore the backup through CafePOS while the register is closed and the cart is empty. Reopen CafePOS to run any required legacy schema migration. The old installation and its database remain available. Confirm sales history, products and receipt settings before using the new installation. Preserve the old product image folder separately if it contains standalone files.
- Keep publishing disabled during upgrade testing. An existing publishing opt-in and its credential remain attached to the same data folder. Set `enable_publishing` to `false` in `menu-production.json` before first launch if you previously enabled it and want to suspend publishing.
- The report date inputs use `YYYY/MM/DD` in the Solar Hijri calendar. Both Persian and English digits are accepted. CSV exports use UTF-8 with a BOM for Excel and include localized transaction and refund times.

## Build on Windows

Use a clean checkout of this release branch, 64-bit CPython 3.13, and Inno Setup 6.4 or newer. These tools are for whoever builds the installer. A café operator only needs the resulting installer.

From the checkout, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging/windows/build.ps1
```

The build uses an isolated Python environment with pinned direct dependencies. It writes the installer and `SHA256SUMS.txt` to `dist\installer`. A different build can have a different checksum. Verify each download against the checksum distributed alongside that installer.

```powershell
Get-FileHash .\CafePOS-1.1.3-Setup.exe -Algorithm SHA256
```

CafePOS 1.1.3 x64 is unsigned. Windows may show a publisher or SmartScreen warning. Obtain Setup from the release distributor and verify its checksum. Vazirmatn is included under its SIL Open Font License, supplied alongside the bundled fonts.

## Edit the public website

Open **منوی آنلاین → ویرایش محتوای منوی آنلاین**. Edit each section, use **پیش‌نمایش محلی** to review text and photos without internet, then choose **ذخیره تغییرات**. The saved fields and images are included in database backups. Product management also accepts public descriptions when adding or editing products.

For opening hours, use one line per day or group of days in the format `روزها | ۱۳:۰۰ | ۲۳:۰۰`. Social links use `عنوان | شناسه | https://…`. Rules use a heading on the first line and a blank line between sections. Blank contact fields are optional. **بازگردانی محتوای اولیه** loads the original Café Masir text and photos into the draft. Save the draft to apply the reset.

The local preview shows the public fields and images. The website has a separate responsive layout. Once publishing is enabled, saving edits queues a new static catalog revision. Deploy the compatible React build before enabling the editor for production. Existing publishing credentials stay in Windows Credential Manager.


## Manage categories

Open **مدیریت دسته‌بندی‌ها** to edit names and descriptions, move categories up or down, and change availability. Disabling a category hides its products from new sales browsing and the public menu. Existing carts, records and backups remain available. Deleting a category with any assigned products requires an active replacement, including when products are inactive. CafePOS moves all assignments in the same transaction.

On the first 1.1.3 launch, CafePOS backs up an existing database under `database_backups` before migrating. Use the pre-migration backup with an older installer if rolling back. The normal publisher configuration stays opt-in. The publisher checks for the compatible website marker before writing category data.


## Windows 8.1 x64 candidate

CafePOS 1.1.2 set `MinVersion=10.0` in Inno Setup. The standard 1.1.3 installer keeps that minimum. The separate `Windows81-x64-Candidate` installer targets Windows 8.1 build 9600 for evaluation and uses the same x64 application binary, Python 3.13 and dependency pins. Build it on a supported Windows development machine with `build.ps1 -IncludeLegacyCandidate`.

Python 3.13 documents Windows 8.1 as a minimum. Its Windows bundle supplies Tcl/Tk, SQLite and OpenSSL. PyInstaller 6.16 documents Windows 8 and newer, and Inno Setup 6 supports Windows 8.1. Pywin32's build 310 minimum is Windows 7. Check the actual print driver, Credential Manager and Tcl/Tk rendering on the target machine. The app retains the Windows 8.1 system title bar and themes the application contents. Native wheels, including the Pillow imaging codecs and the python-bidi Rust extension, must load successfully on the target. CustomTkinter also depends on the Windows 8.1 DPI APIs. The remaining direct dependencies (qrcode, arabic-reshaper, keyring's Python layer, jdatetime and jalali-core) are Python code; qrcode uses Pillow for image output and keyring calls the native Windows credential API. These component minimums do not certify the complete packaged app.

Pillow was updated from 11.3.0 to 13.0.0 after finding published decoder advisories against the previous pin. Prefer the standard installer on a supported Windows system. Microsoft ended security updates for Windows 8.1 Pro on January 10, 2023. The 8.1 artifact is for isolated testing with a disposable copy of the database; it has not been tested on an actual Windows 8.1 system.

For a read-only network and runtime test, run the following in PowerShell under the account that will operate the till. The command uses the packaged runtime and writes a JSON report. It reads public GitHub and Pages endpoints, uses TLS 1.2 or newer with certificate and hostname validation, and creates and removes a uniquely named dummy Credential Manager entry. It does not retrieve the saved token or publish menu changes.

```powershell
$exe = Join-Path $env:LOCALAPPDATA 'Programs\CafePOS\CafePOS.exe'
$report = Join-Path $env:TEMP 'CafePOS-compatibility.json'
Start-Process $exe -Wait -ArgumentList @('--compatibility-check', ('"' + $report + '"'))
Get-Content $report
```

Check the system clock and trusted CA store if TLS fails. Keep certificate verification enabled. An authenticated GitHub sync, thermal printing, backup/restore and all till operations must be verified on a genuine Windows 8.1 installation before considering this candidate.

## Startup contention and rollback

CafePOS now locks the local profile while the till or restore worker uses it. A duplicate launch exits with a Persian message. An external program holding a SQLite lock can still prevent a migration. Close that program and retry after the lock is released. CafePOS waits up to 15 seconds per startup SQLite lock acquisition and does not change the schema if it cannot acquire the migration transaction. Keep `cafe.db` on a local disk and preserve any automatic pre-migration backup.

On Windows 10/11, an existing schema 2 database can be used after reinstalling 1.1.2. Close CafePOS and the restore worker, copy the full data folder first, and reinstall the previous installer with the same account. If upgrading from schema 1 and rolling back to a build that needs schema 1, use the pre-migration backup; retain a separate copy of the newer database with any new sales. The 1.1.2 installer still requires Windows 10/11.
