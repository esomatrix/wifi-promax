"""Open the local Wifi ProMax dashboard and own the measuring service's lifetime."""

import fcntl
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading


ROOT = Path(__file__).resolve().parent
READY = re.compile(r"^Wifi ProMax(?: \(demo data\))?: (http://127\.0\.0\.1:\d+/)\s")


def server_command(args):
    return [sys.executable, "-I", "-B", str(ROOT / "dashboard" / "server.py"), *args]


def launch_browser(url):
    subprocess.Popen(
        ["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


def read_service_output(service, lines):
    with service.stdout:
        for line in service.stdout:
            lines.put(line.strip())


def open_panel(args, lock):
    import tkinter as tk
    from tkinter import messagebox, ttk

    panel = tk.Tk()
    panel.title("Wifi ProMax")
    panel.resizable(False, False)
    frame = ttk.Frame(panel, padding=24)
    frame.grid()
    ttk.Label(frame, text="Wifi ProMax", font=("TkDefaultFont", 16, "bold")).grid(sticky="w")
    status = tk.StringVar(value="Starting the local dashboard…")
    ttk.Label(frame, textvariable=status, wraplength=360).grid(sticky="w", pady=(8, 16))
    controls = ttk.Frame(frame)
    controls.grid(sticky="ew")
    open_button = ttk.Button(controls, text="Open dashboard", state="disabled")
    open_button.pack(side="left")

    try:
        service = subprocess.Popen(
            server_command(["--app", *args]), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
    except OSError as error:
        messagebox.showerror("Wifi ProMax", f"The dashboard could not start.\n\n{error}", parent=panel)
        panel.destroy()
        return 1

    lines = queue.SimpleQueue()
    threading.Thread(target=read_service_output, args=(service, lines), daemon=True).start()
    url = None
    last_line = ""

    def open_dashboard():
        try:
            launch_browser(url)
        except OSError:
            status.set(f"Open this address in your browser: {url}")

    def check_service():
        nonlocal url, last_line
        while not lines.empty():
            last_line = lines.get()
            match = READY.match(last_line)
            if url is None and match:
                url = match.group(1)
                lock.seek(0)
                lock.truncate()
                lock.write(url + "\n")
                lock.flush()
                status.set("The dashboard is running in your browser. Close this window to stop it.")
                open_button.configure(state="normal")
                open_dashboard()

        if service.poll() is None:
            panel.after(150, check_service)
        else:
            open_button.configure(state="disabled")
            status.set(f"The dashboard stopped.\n\n{last_line}")

    def close_panel():
        if service.poll() is None:
            service.terminate()
            try:
                service.wait(timeout=3)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait()
        panel.destroy()

    ttk.Button(controls, text="Quit", command=close_panel).pack(side="right", padx=(12, 0))
    panel.protocol("WM_DELETE_WINDOW", close_panel)
    open_button.configure(command=open_dashboard)
    panel.after(0, check_service)
    panel.mainloop()
    return 0


def main(args):
    if "--headless" in args:
        args.remove("--headless")
        command = server_command(args)
        os.execv(command[0], command)

    from tkinter import TclError, messagebox

    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    directory = runtime / "wifi-promax"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / "launcher.lock").open("a+", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            url = lock.read(80).strip()
            if re.fullmatch(r"http://127\.0\.0\.1:\d+/", url):
                launch_browser(url)
            else:
                messagebox.showinfo("Wifi ProMax", "Wifi ProMax is already starting.")
            return 0

        lock.seek(0)
        lock.truncate()
        try:
            return open_panel(args, lock)
        except TclError as error:
            print(f"Wifi ProMax needs a desktop session: {error}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
