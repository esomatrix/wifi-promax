"""Checks for the Windows app's start and stop steps (windows/wifi_promax.py).
They run on any system, with the window and the browser replaced by stand-ins:
    python3 -m unittest windows/test_launcher.py
"""
import http.client
import os
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = tempfile.mkdtemp()
os.environ["WIFITUNER_DATA"] = DATA
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "dashboard"))

import server  # noqa: E402
import wifi_promax as app  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(port):
    """True if a dashboard answers at the port."""
    return server.is_this_dashboard(port)


class StartAndStop(unittest.TestCase):
    def setUp(self):
        server.PORT = free_port()
        self.sampler = mock.patch.object(server, "sampler", lambda: None)
        self.sampler.start()
        self.addCleanup(self.sampler.stop)

    def test_serves_the_dashboard_then_stops_and_saves(self):
        port = server.PORT
        httpd = app.start(server)
        self.assertTrue(answers(port))
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        conn.request("GET", "/")
        page = conn.getresponse()
        self.assertEqual(page.status, 200)
        self.assertIn(b"Wifi ProMax", page.read())
        conn.close()
        with mock.patch.object(server, "save_state") as state, mock.patch.object(server.H, "save") as history:
            app.stop(server, httpd)
        self.assertFalse(answers(port))
        state.assert_called_once()
        history.assert_called_once()

    def test_another_program_has_the_address(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", server.PORT))
            other.listen(1)
            taken = server.PORT
            httpd = app.start(server)
            self.addCleanup(app.stop, server, httpd)
            self.assertNotEqual(server.PORT, taken)
            self.assertTrue(answers(server.PORT))       # the page accepts its new address

    def test_a_dashboard_started_another_way_is_left_alone(self):
        first = app.start(server)
        self.addCleanup(app.stop, server, first)
        self.assertIsNone(app.start(server))


class WholeRun(unittest.TestCase):
    def setUp(self):
        server.PORT = free_port()
        self.port_file = os.path.join(DATA, "app-port.txt")
        for patch in (mock.patch.object(server, "sampler", lambda: None),
                      mock.patch.object(server, "save_state"), mock.patch.object(server.H, "save"),
                      # On Windows the real ones would take the installed app's "already open" mark
                      # and put message boxes on the screen.
                      mock.patch.object(app, "first_copy", lambda: True), mock.patch.object(app, "message")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_open_then_quit(self):
        seen = {}

        def fake_window(url):                   # what is true while the window is open
            seen["url"] = url
            seen["answers"] = answers(server.PORT)
            with open(self.port_file) as f:
                seen["port_file"] = f.read()

        with mock.patch.object(app, "window", fake_window):
            self.assertEqual(app.main(), 0)
        self.assertEqual(seen, {"url": "http://127.0.0.1:%d/" % server.PORT, "answers": True,
                                "port_file": str(server.PORT)})
        self.assertFalse(answers(server.PORT))
        self.assertFalse(os.path.exists(self.port_file))
        server.save_state.assert_called_once()

    def test_second_copy_shows_the_first_and_starts_nothing(self):
        port = server.PORT
        first = app.start(server)
        self.addCleanup(app.stop, server, first)
        with open(self.port_file, "w") as f:
            f.write(str(port))
        self.addCleanup(os.remove, self.port_file)
        server.PORT = free_port()               # the usual address, which the first copy could not get
        with mock.patch.object(app, "first_copy", lambda: False), mock.patch.object(app, "window") as window, \
                mock.patch.object(app.webbrowser, "open") as browser:
            self.assertEqual(app.main(), 0)
        browser.assert_called_once_with("http://127.0.0.1:%d/" % port)
        window.assert_not_called()

    def test_second_copy_that_finds_nothing_says_so(self):
        with mock.patch.object(app, "first_copy", lambda: False), mock.patch.object(app, "message") as message, \
                mock.patch.object(app, "show_running", lambda *a: False), mock.patch.object(app, "window") as window:
            self.assertEqual(app.main(), 0)
        message.assert_called_once()
        window.assert_not_called()

    def test_cannot_start_is_reported(self):
        with mock.patch.object(app, "start", side_effect=OSError("no network")), \
                mock.patch.object(app, "message") as message, mock.patch.object(app, "window") as window:
            self.assertEqual(app.main(), 1)
        self.assertTrue(message.call_args[1]["error"])
        window.assert_not_called()

    def test_still_saves_when_the_window_fails(self):
        with mock.patch.object(app, "window", side_effect=RuntimeError("window broke")):
            with self.assertRaises(RuntimeError):
                app.main()
        self.assertFalse(answers(server.PORT))
        server.save_state.assert_called_once()


@unittest.skipUnless(app.IS_WINDOWS, "the icon next to the clock is for Windows")
class TrayIcon(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title("Wifi ProMax tray test")
        self.addCleanup(self.close_window)
        self.icon = app.add_tray(self.root, "http://127.0.0.1:1/")
        self.assertIsNotNone(self.icon)
        self.addCleanup(self.icon.close)
        self.root.update()

    def close_window(self):
        try:
            self.root.destroy()
        except Exception:
            pass                                # already closed by the test

    def run_for(self, seconds=0.6):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            time.sleep(0.02)

    def click(self, what):
        """What Windows sends the icon's hidden window when the icon is double-clicked."""
        import tray
        self.icon._user.PostMessageW(self.icon._window, tray.WM_ICON, 0, what)

    def test_its_picture_is_there(self):
        self.assertTrue(os.path.isfile(app.TRAY_ICON))
        self.assertTrue(os.path.isfile(app.TRAY_ICON_LIGHT))

    def test_the_picture_follows_the_taskbar_colour(self):
        import tray
        for light, wanted in ((True, app.TRAY_ICON_LIGHT), (False, app.TRAY_ICON)):
            with mock.patch.object(tray, "light_taskbar", lambda: light):
                self.click_setting_change()
                self.run_for()
            self.assertEqual(self.icon.shown_file, wanted)

    def click_setting_change(self):
        import tray
        import ctypes
        send = ctypes.WinDLL("user32").SendMessageW          # Windows sends this one, it cannot be posted
        send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        send(self.icon._window, tray.WM_SETTINGCHANGE, None, None)

    def test_minimize_hides_and_the_menu_brings_it_back(self):
        self.root.iconify()
        self.run_for()
        self.assertEqual(self.root.state(), "withdrawn")
        self.icon.events.put("show")
        self.run_for()
        self.assertEqual(self.root.state(), "normal")

    def test_double_click_opens_the_dashboard(self):
        import tray
        with mock.patch.object(app.webbrowser, "open") as browser:
            self.click(tray.WM_LBUTTONDBLCLK)
            self.run_for()
        browser.assert_called_once_with("http://127.0.0.1:1/")

    def test_quit_closes_the_window(self):
        import tkinter as tk
        self.icon.events.put("quit")
        end = time.time() + 3
        with self.assertRaises(tk.TclError):
            while time.time() < end:
                self.root.update()
                self.root.state()

    def test_the_installer_can_still_close_a_hidden_window(self):
        import ctypes
        closed = []
        self.root.protocol("WM_DELETE_WINDOW", lambda: closed.append(True))
        self.root.iconify()
        self.run_for()
        user = ctypes.WinDLL("user32")
        user.FindWindowW.restype = ctypes.c_void_p
        user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        found = user.FindWindowW("TkTopLevel", "Wifi ProMax tray test")      # as installer.nsi looks for it
        self.assertTrue(found)
        user.PostMessageW(found, 0x0010, None, None)
        self.run_for()
        self.assertEqual(closed, [True])

    def test_closing_the_icon_ends_its_thread(self):
        self.icon.close()
        self.icon.close()
        self.assertFalse(self.icon._thread.is_alive())


class Window(unittest.TestCase):
    def test_no_window_toolkit_falls_back_to_a_message(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}), mock.patch.object(app, "message") as message, \
                mock.patch.object(app.webbrowser, "open") as browser, mock.patch.object(app.traceback, "print_exc"):
            app.window("http://127.0.0.1:1/")
        browser.assert_called_once_with("http://127.0.0.1:1/")
        message.assert_called_once()

    def test_log_file_only_when_there_is_nowhere_to_print(self):
        before = sys.stdout, sys.stderr
        app.keep_log(DATA)
        self.assertEqual((sys.stdout, sys.stderr), before)
        try:
            sys.stdout = None
            app.keep_log(DATA)
            print("hello")
            sys.stdout.close()
        finally:
            sys.stdout, sys.stderr = before
        with open(os.path.join(DATA, "app.log")) as f:
            self.assertEqual(f.read(), "hello\n")


if __name__ == "__main__":
    unittest.main()
