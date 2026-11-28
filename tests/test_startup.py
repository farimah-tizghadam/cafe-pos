"""Exercise the real CTk first-show path with an isolated database."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def run_probe(legacy):
    import customtkinter as ctk
    from customtkinter.windows import ctk_tk
    import database
    import menu_sync
    import sales_screen

    if sys.platform.startswith("linux"):
        # Only the native title-bar call and printer binding are substituted.
        # CTk's Windows visibility logic and the Tk event loop run as shipped.
        sys.modules["win32print"] = SimpleNamespace()
        ctk_tk.sys = SimpleNamespace(platform="win32")
        native = ctk_tk.ctypes
        ctk_tk.ctypes = SimpleNamespace(
            windll=SimpleNamespace(
                user32=SimpleNamespace(GetParent=lambda handle: handle),
                dwmapi=SimpleNamespace(DwmSetWindowAttribute=lambda *_args: 0),
            ),
            byref=native.byref, c_int=native.c_int, sizeof=native.sizeof,
        )
    import gui

    with TemporaryDirectory() as directory:
        path = Path(directory) / "cafe.db"
        def test_path():
            return path
        database.get_database_path = test_path
        menu_sync.get_database_path = test_path
        sales_screen.get_database_path = test_path

        original_root = ctk.CTk
        observed = {}
        root = None

        def make_root():
            nonlocal root
            root = original_root()

            def observe():
                observed.update(state=root.state(), mapped=bool(root.winfo_ismapped()),
                                width=root.winfo_width(), height=root.winfo_height(),
                                has_widgets=bool(root.winfo_children()))
                root.quit()

            mainloop = root.mainloop

            def observe_in_mainloop():
                root.after(1200, observe)
                mainloop()

            root.mainloop = observe_in_mainloop
            return root

        ctk.set_appearance_mode("Light")
        if legacy:
            database.initialize_database()
            root = make_root()
            root.withdraw()
            root.deiconify()
            gui.CafePOS(root)
            root.mainloop()
        else:
            with patch.object(gui.ctk, "CTk", side_effect=make_root):
                assert gui.main() == 0
        root.destroy()
        assert not (Path(directory) / "menu-production.json").exists()
        print("STARTUP_RESULT " + json.dumps(observed))


@unittest.skipUnless(
    sys.platform == "win32" or (sys.platform.startswith("linux") and os.environ.get("DISPLAY")),
    "Requires a graphical Windows or X11 session",
)
class StartupTests(unittest.TestCase):
    def probe(self, variant):
        environment = os.environ.copy()
        repo = Path(__file__).resolve().parents[1]
        environment["PYTHONPATH"] = os.pathsep.join(
            filter(None, [str(repo), environment.get("PYTHONPATH")])
        )
        completed = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--probe", variant],
            cwd=repo, env=environment, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        line = next(line for line in completed.stdout.splitlines() if line.startswith("STARTUP_RESULT "))
        return json.loads(line.removeprefix("STARTUP_RESULT "))

    def test_cafepos_main_maps_the_window(self):
        state = self.probe("fixed")
        self.assertEqual(state["state"], "normal")
        self.assertTrue(state["mapped"])
        self.assertTrue(state["has_widgets"])
        self.assertGreaterEqual(state["width"], 880)
        self.assertGreaterEqual(state["height"], 560)

    def test_old_withdraw_sequence_reproduces_customtkinter_522_bug(self):
        import customtkinter as ctk

        if ctk.__version__ != "5.2.2":
            self.skipTest("The negative control targets CustomTkinter 5.2.2")
        state = self.probe("legacy")
        self.assertEqual(state["state"], "withdrawn")
        self.assertFalse(state["mapped"])
        self.assertTrue(state["has_widgets"])


if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    run_probe(sys.argv[2] == "legacy")
