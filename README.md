# cafe-pos
this is an ofline application for managing the cafe's orders and finanses

## Online menu

The online menu publishes active products from the local CafePOS database. CafePOS
continues running offline and retries pending changes in the background whenever
the app is open. The public site serves the last complete menu from cloud storage.

### For café staff

- Open **مدیریت محصولات**. Add a product with an optional photo, or select an
  existing product to rename it, change its price or category, replace its photo,
  or deactivate it. Saving a change updates the local POS immediately.
- Open **منوی آنلاین** to see the publication status, open the public website,
  or save the printable QR PNG. Print it after the live menu has been verified
  on a phone. Menu edits keep using the same QR code while the URL stays the same.
- Product photos added through CafePOS are included in normal SQLite backups.
  Restoring a backup restores its menu and publishes it when CafePOS is online.
  Receipt history retains the names recorded for completed sales after menu edits.

### One-time installation

1. Keep the café's existing `cafe.db` alongside the app or executable. Make a
   backup before upgrading. The source ZIP contains no café database.
2. On Windows with Python 3.9 or newer, run
   `py -m pip install -r requirements.txt` and `py gui.py`.
   To build Windows executables, install PyInstaller and use the existing
   `CafePOS.spec` and `CafePOSRestore.spec`. Place the restore executable beside
   the POS executable, as in the original installation.
3. Follow the website README to provision Supabase and deploy GitHub Pages.
   Copy `menu-sync.example.json` to `menu-sync.json` beside the café database.
   Fill in the deployed public URL, Supabase project URL, publishable key
   and dedicated publisher email. The publishable key is public. Keep all
   Supabase secret and service-role keys out of the POS and website.
4. Start CafePOS under the Windows account used day to day. In **منوی آنلاین**,
   choose **تنظیم رمز حساب انتشار** and enter the dedicated account password
   once. CafePOS stores it in Windows Credential Manager for that Windows user.
   To rotate it, update the dedicated user in Supabase and enter the new
   password in this same dialog.
5. Check **منوی آنلاین** for a successful first publication from the café's
   actual database. An empty database publishes an empty menu. Use one CafePOS
   installation as the publisher and avoid starting two publishing instances.
   The app checks for edits every five seconds and retries with a delay of up
   to one minute if publication fails.
6. Open the live menu on a phone. Then use **ذخیره کد QR** to export the
   printable PNG. Keep the canonical HTTPS URL stable after printing.

Café staff manage products and photos in CafePOS after this one-time setup.

Run the menu and database regression tests with `py -m unittest discover -s tests -v`.
