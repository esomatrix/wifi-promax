"""The Wifi ProMax icon next to the Windows clock. Uses only what Windows and Python provide.

Tray(icon_file, tooltip, items, light_file) shows it, with light_file on a light taskbar. items is a list of (event name, menu text); the first one
also happens on a double-click. The icon lives on its own thread, which never touches the app's
window: it puts event names in .events, and the window reads them from there.
"""
import ctypes
import queue
import threading
import winreg
from ctypes import wintypes

WM_DESTROY, WM_CLOSE, WM_NULL = 0x0002, 0x0010, 0x0000
WM_SETTINGCHANGE = 0x001A
WM_LBUTTONDBLCLK, WM_RBUTTONUP, WM_CONTEXTMENU = 0x0203, 0x0205, 0x007B
WM_ICON = 0x8000 + 1                    # our own message: something happened to the icon
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
MF_STRING, TPM_RIGHTBUTTON, TPM_RETURNCMD = 0, 0x2, 0x100
IDI_APPLICATION = 32512

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


def icon_size(user):
    """The side, in pixels, of an icon next to the clock. This program is not told about screen
    scaling, so its own measurements say 16 on every screen; the taskbar knows the real scale."""
    try:
        user.FindWindowW.restype, user.FindWindowW.argtypes = wintypes.HWND, (wintypes.LPCWSTR, wintypes.LPCWSTR)
        user.GetDpiForWindow.restype, user.GetDpiForWindow.argtypes = wintypes.UINT, (wintypes.HWND,)
        taskbar = user.FindWindowW("Shell_TrayWnd", None)
        dpi = user.GetDpiForWindow(taskbar) if taskbar else 0
    except AttributeError:                      # an older Windows 10
        dpi = 0
    return round(16 * dpi / 96) if dpi else 32      # a larger picture scaled down stays sharp


def light_taskbar():
    """True if the person has chosen a light taskbar."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "SystemUsesLightTheme")[0] == 1
    except OSError:
        return False


def _libraries():
    """Our own copies, with the argument types said: without them 64-bit handles get cut short."""
    user, shell, kernel = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "shell32", "kernel32"))

    def declare(dll, name, result, *args):
        function = getattr(dll, name)
        function.restype, function.argtypes = result, args

    declare(kernel, "GetModuleHandleW", wintypes.HMODULE, wintypes.LPCWSTR)
    declare(shell, "Shell_NotifyIconW", wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATA))
    declare(user, "RegisterClassW", wintypes.ATOM, ctypes.POINTER(WNDCLASS))
    declare(user, "UnregisterClassW", wintypes.BOOL, wintypes.LPCWSTR, wintypes.HINSTANCE)
    declare(user, "CreateWindowExW", wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
            wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
    declare(user, "DefWindowProcW", LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    declare(user, "DestroyWindow", wintypes.BOOL, wintypes.HWND)
    declare(user, "RegisterWindowMessageW", wintypes.UINT, wintypes.LPCWSTR)
    declare(user, "GetMessageW", wintypes.BOOL, ctypes.POINTER(wintypes.MSG), wintypes.HWND,
            wintypes.UINT, wintypes.UINT)
    declare(user, "TranslateMessage", wintypes.BOOL, ctypes.POINTER(wintypes.MSG))
    declare(user, "DispatchMessageW", LRESULT, ctypes.POINTER(wintypes.MSG))
    declare(user, "PostMessageW", wintypes.BOOL, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    declare(user, "PostQuitMessage", None, ctypes.c_int)
    declare(user, "LoadImageW", wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT)
    declare(user, "LoadIconW", wintypes.HICON, wintypes.HINSTANCE, ctypes.c_void_p)
    declare(user, "DestroyIcon", wintypes.BOOL, wintypes.HICON)
    declare(user, "CreatePopupMenu", wintypes.HMENU)
    declare(user, "AppendMenuW", wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR)
    declare(user, "SetMenuDefaultItem", wintypes.BOOL, wintypes.HMENU, wintypes.UINT, wintypes.UINT)
    declare(user, "TrackPopupMenu", ctypes.c_int, wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wintypes.HWND, wintypes.LPVOID)
    declare(user, "DestroyMenu", wintypes.BOOL, wintypes.HMENU)
    declare(user, "GetCursorPos", wintypes.BOOL, ctypes.POINTER(wintypes.POINT))
    declare(user, "SetForegroundWindow", wintypes.BOOL, wintypes.HWND)
    return user, shell, kernel


class Tray:
    def __init__(self, icon_file, tooltip, items, light_file=None):
        """Raises OSError if Windows will not show the icon."""
        self.events = queue.SimpleQueue()
        self.items = list(items)
        self._icon_file, self._light_file, self._tooltip = icon_file, light_file or icon_file, tooltip
        self._icon, self._own_icon, self.shown_file = None, False, None
        self._user, self._shell, self._kernel = _libraries()
        self._window, self._error = None, None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(5) or self._error:
            self.close()
            raise OSError(self._error or "the tray icon did not appear")

    def close(self):
        """Takes the icon away. Safe to call twice."""
        if self._window:
            self._user.PostMessageW(self._window, WM_CLOSE, 0, 0)
        self._thread.join(5)

    def _data(self, window):
        data = NOTIFYICONDATA()
        data.cbSize = ctypes.sizeof(NOTIFYICONDATA)
        data.hWnd, data.uID = window, 1
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = WM_ICON
        data.hIcon = self._icon
        data.szTip = self._tooltip[:127]
        return data

    def _load(self):
        """Loads the picture that suits the taskbar's colour. True if it is not the one already loaded."""
        wanted = self._light_file if light_taskbar() else self._icon_file
        if wanted == self.shown_file:
            return False
        user, old, own_old = self._user, self._icon, self._own_icon
        side = icon_size(user)
        self._icon = user.LoadImageW(None, wanted, IMAGE_ICON, side, side, LR_LOADFROMFILE)
        self._own_icon = bool(self._icon)
        if not self._own_icon:
            self._icon = user.LoadIconW(None, IDI_APPLICATION)
        if own_old:
            user.DestroyIcon(old)
        self.shown_file = wanted
        return True

    def _add(self, window):
        return self._shell.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._data(window)))

    def _menu(self, window):
        user = self._user
        menu = user.CreatePopupMenu()
        for number, (_, text) in enumerate(self.items, 1):
            user.AppendMenuW(menu, MF_STRING, number, text)
        user.SetMenuDefaultItem(menu, 1, 0)
        point = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(point))
        user.SetForegroundWindow(window)            # so that a click elsewhere closes the menu
        chosen = user.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, point.x, point.y, 0, window, None)
        user.PostMessageW(window, WM_NULL, 0, 0)
        user.DestroyMenu(menu)
        if chosen:
            self.events.put(self.items[chosen - 1][0])

    def _handle(self, window, message, wparam, lparam):
        if message == WM_ICON:
            if lparam == WM_LBUTTONDBLCLK:
                self.events.put(self.items[0][0])
            elif lparam in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._menu(window)
            return 0
        if message == self._taskbar_back:           # Explorer restarted and forgot every icon
            self._add(window)
            return 0
        if message == WM_SETTINGCHANGE:             # perhaps the taskbar changed between dark and light
            if self._load():
                self._shell.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._data(window)))
        if message == WM_DESTROY:
            self._shell.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._data(window)))
            self._user.PostQuitMessage(0)
            return 0
        return self._user.DefWindowProcW(window, message, wparam, lparam)

    def _run(self):
        user = self._user
        name = "WifiProMax.Tray.%d" % id(self)
        instance = self._kernel.GetModuleHandleW(None)
        try:
            self._taskbar_back = user.RegisterWindowMessageW("TaskbarCreated")
            self._load()
            procedure = WNDPROC(self._handle)       # kept alive for as long as this function runs
            kind = WNDCLASS(lpfnWndProc=procedure, hInstance=instance, lpszClassName=name)
            if not user.RegisterClassW(ctypes.byref(kind)):
                raise ctypes.WinError(ctypes.get_last_error())
            # A window that is never shown: it only receives what happens to the icon.
            window = user.CreateWindowExW(0, name, name, 0, 0, 0, 0, 0, None, None, instance, None)
            if not window:
                raise ctypes.WinError(ctypes.get_last_error())
            if not self._add(window):
                user.DestroyWindow(window)
                raise OSError("Windows did not accept the tray icon")
            self._window = window
            self._ready.set()
            message = wintypes.MSG()
            while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user.TranslateMessage(ctypes.byref(message))
                user.DispatchMessageW(ctypes.byref(message))
        except Exception as e:
            self._error = str(e) or type(e).__name__
        finally:
            self._window = None
            user.UnregisterClassW(name, instance)
            if self._own_icon:
                user.DestroyIcon(self._icon)
            self._ready.set()
