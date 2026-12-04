"""Wifi ProMax for Windows: what the Start menu entry runs.

It starts the dashboard inside this one program, opens it in the default browser and shows a
small window. Minimizing that window puts it away next to the clock, where an icon stays while
Wifi ProMax runs. Closing the window, or Quit on the icon, stops Wifi ProMax. Starting it a
second time only shows the dashboard that is already running.

"Wifi ProMax.exe" (launcher.c) runs this file with the Python that is installed next to it.
"""
import ctypes
import os
import sys
import threading
import time
import traceback
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "Wifi ProMax"
MUTEX = "WifiProMax.Running"        # installer.nsi looks for the same name to see if the app is open
ICON = os.path.join(HERE, "WifiProMax.ico")
TRAY_ICON = os.path.join(HERE, "WifiProMaxTray.ico")      # see make_tray_icon.py
TRAY_ICON_LIGHT = os.path.join(HERE, "WifiProMaxTrayLight.ico")
ALREADY_EXISTS = 183
IS_WINDOWS = sys.platform.startswith("win")

# The dashboard sits next to this file once installed, and one folder up in the source tree.
DASHBOARD = os.path.join(HERE, "dashboard")
if not os.path.isdir(DASHBOARD):
    DASHBOARD = os.path.join(os.path.dirname(HERE), "dashboard")


def keep_log(folder):
    """A program started from the Start menu has nowhere to print, so what it says goes to a file."""
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(os.path.join(folder, "app.log"), "w", encoding="utf-8", buffering=1)


def first_copy():
    """True if no other copy of the app is open. Windows keeps the name until this program ends."""
    if not IS_WINDOWS:
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    first_copy.handle = kernel32.CreateMutexW(None, False, MUTEX)
    return ctypes.get_last_error() != ALREADY_EXISTS


def message(text, error=False):
    """A plain Windows message box. It returns when the person presses OK."""
    if IS_WINDOWS:
        ctypes.windll.user32.MessageBoxW(None, text, NAME, 0x10 if error else 0x40)
    else:
        print(text)


def start(server):
    """Starts the dashboard in this program and returns its web server.
    Returns None when a dashboard started another way already has the address.
    The same steps as server.main(), without waiting there."""
    try:
        httpd = server.Server(("127.0.0.1", server.PORT), server.Handler)
    except OSError:
        if server.is_this_dashboard(server.PORT):
            return None
        httpd = server.Server(("127.0.0.1", 0), server.Handler)     # another program has the usual address
        server.PORT = httpd.server_address[1]
    threading.Thread(target=server.sampler, daemon=True).start()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def stop(server, httpd):
    """Stops the web server and saves what the dashboard remembers."""
    httpd.shutdown()
    httpd.server_close()
    server.save_state()
    server.H.save()


def show_running(server, port_file, wait=8):
    """Opens the dashboard of the copy that is already open. True if it was found."""
    end = time.time() + wait
    while True:
        try:
            with open(port_file) as f:
                port = int(f.read().strip())
        except (OSError, ValueError):
            port = server.PORT
        if server.is_this_dashboard(port):
            webbrowser.open("http://127.0.0.1:%d/" % port)
            return True
        if time.time() > end:                   # the other copy may still be starting
            return False
        time.sleep(0.5)


def add_tray(root, url):
    """Puts the icon next to the clock and returns it, or None if that is not possible: the window
    then stays an ordinary one. Minimizing hides the window only while there is an icon to bring it back."""
    if not IS_WINDOWS:
        return None
    try:
        if HERE not in sys.path:                # "Wifi ProMax.exe" runs Python with -I, which leaves it out
            sys.path.insert(0, HERE)
        import tray
        icon = tray.Tray(TRAY_ICON, "Wifi ProMax is running",
                         [("open", "Open dashboard"), ("show", "Show window"), ("quit", "Quit")],
                         light_file=TRAY_ICON_LIGHT)
    except Exception:
        traceback.print_exc()
        return None

    def minimized(event):
        if event.widget is root and root.state() == "iconic":
            root.withdraw()

    def listen():
        while not icon.events.empty():
            event = icon.events.get()
            if event == "quit":
                root.destroy()
                return
            if event == "open":
                webbrowser.open(url)
            else:
                root.deiconify()
                root.lift()
                root.focus_force()
        root.after(200, listen)

    root.bind("<Unmap>", minimized)
    root.after(200, listen)
    return icon


def window(url):
    """The small window. Returns when the person closes it or presses Quit."""
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception:                           # no window toolkit: a message box does the same job
        traceback.print_exc()
        webbrowser.open(url)
        message("Wifi ProMax is running. The dashboard is open in your browser.\n\n"
                "Press OK to stop Wifi ProMax.")
        return
    root.title(NAME)
    root.resizable(False, False)
    try:
        root.iconbitmap(ICON)
    except tk.TclError:
        pass
    box = ttk.Frame(root, padding=22)
    box.grid()
    ttk.Label(box, text="Wifi ProMax is running", font=("Segoe UI", 13, "bold")).grid(sticky="w", columnspan=2)
    ttk.Label(box, text="The dashboard is open in your browser.\nMinimize to keep it next to the clock.\n"
                   "Close this window to stop Wifi ProMax.",
              justify="left").grid(sticky="w", columnspan=2, pady=(6, 16))
    ttk.Button(box, text="Open dashboard", command=lambda: webbrowser.open(url)).grid(row=2, column=0, sticky="w")
    ttk.Button(box, text="Quit", command=root.destroy).grid(row=2, column=1, sticky="e", padx=(40, 0))
    root.update_idletasks()
    x = (root.winfo_screenwidth() - root.winfo_width()) // 2
    y = (root.winfo_screenheight() - root.winfo_height()) // 3
    root.geometry("+%d+%d" % (x, y))
    root.after(300, lambda: webbrowser.open(url))   # after the window, so the browser ends up in front
    icon = add_tray(root, url)
    try:
        root.mainloop()
    finally:
        if icon:
            icon.close()


def main():
    sys.path.insert(0, DASHBOARD)
    from util import data_dir
    folder = data_dir()
    os.makedirs(folder, exist_ok=True)
    keep_log(folder)
    import server
    port_file = os.path.join(folder, "app-port.txt")

    if not first_copy():
        if not show_running(server, port_file):
            message("Wifi ProMax is already open. Look for its window on the taskbar.")
        return 0
    try:
        httpd = start(server)
    except OSError as e:
        message("Wifi ProMax could not start: %s" % e, error=True)
        return 1
    url = "http://127.0.0.1:%d/" % server.PORT
    if httpd is None:                           # started another way, for example the older start file
        webbrowser.open(url)
        return 0
    with open(port_file, "w") as f:
        f.write(str(server.PORT))
    try:
        window(url)
    finally:
        stop(server, httpd)
        try:
            os.remove(port_file)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        message("Wifi ProMax could not start. Install it again, and if that does not help, "
                "send the file app.log from the folder %LOCALAPPDATA%\\WifiTuner.", error=True)
        code = 1
    sys.exit(code)
