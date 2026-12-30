"""Live pictures of other windows, drawn by Windows itself.

Windows can show any window a second time, smaller and cropped, inside another window (DWM
thumbnails, what the taskbar previews use). The picture is the same frame at the same moment:
nothing is captured or copied, and nothing touches the program that is shown. The source may be
covered by other windows, but not minimized.
"""
import ctypes
from ctypes import wintypes

user = ctypes.WinDLL('user32', use_last_error=True)
dwm = ctypes.WinDLL('dwmapi')
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
gdi = ctypes.WinDLL('gdi32')

LRESULT = ctypes.c_ssize_t
PROCEDURE = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
VISITOR = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

TOPMOST, TRANSPARENT, TOOLWINDOW, LAYERED, NOACTIVATE = 0x8, 0x20, 0x80, 0x80000, 0x8000000
POPUP = 0x80000000
KEEP_SIZE, KEEP_PLACE, STAY_INACTIVE, SHOW, HIDE, NO_OWNER_ORDER = 0x1, 0x2, 0x10, 0x40, 0x80, 0x200


class WindowClass(ctypes.Structure):
    _fields_ = [('style', wintypes.UINT), ('procedure', PROCEDURE), ('extra', ctypes.c_int),
                ('window_extra', ctypes.c_int), ('instance', wintypes.HINSTANCE), ('icon', wintypes.HANDLE),
                ('cursor', wintypes.HANDLE), ('background', wintypes.HANDLE), ('menu', wintypes.LPCWSTR),
                ('name', wintypes.LPCWSTR)]


class Size(ctypes.Structure):
    _fields_ = [('w', ctypes.c_long), ('h', ctypes.c_long)]


class Properties(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('flags', wintypes.DWORD), ('to', wintypes.RECT), ('part', wintypes.RECT),
                ('opacity', ctypes.c_ubyte), ('visible', wintypes.BOOL), ('client_only', wintypes.BOOL)]


for function, result, *arguments in (
        (user.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
         wintypes.LPVOID),
        (user.DefWindowProcW, LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        (user.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WindowClass)),
        (user.DestroyWindow, wintypes.BOOL, wintypes.HWND),
        (user.SetWindowPos, wintypes.BOOL, wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         ctypes.c_int, wintypes.UINT),
        (user.SetLayeredWindowAttributes, wintypes.BOOL, wintypes.HWND, wintypes.COLORREF, ctypes.c_ubyte,
         wintypes.DWORD),
        (user.IsWindow, wintypes.BOOL, wintypes.HWND),
        (user.IsIconic, wintypes.BOOL, wintypes.HWND),
        (user.IsWindowVisible, wintypes.BOOL, wintypes.HWND),
        (user.GetForegroundWindow, wintypes.HWND),
        (user.GetWindow, wintypes.HWND, wintypes.HWND, wintypes.UINT),
        (user.GetWindowLongW, wintypes.LONG, wintypes.HWND, ctypes.c_int),
        (user.GetClientRect, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.RECT)),
        (user.ClientToScreen, wintypes.BOOL, wintypes.HWND, ctypes.POINTER(wintypes.POINT)),
        (user.GetWindowTextW, ctypes.c_int, wintypes.HWND, wintypes.LPWSTR, ctypes.c_int),
        (user.GetWindowThreadProcessId, wintypes.DWORD, wintypes.HWND, ctypes.POINTER(wintypes.DWORD)),
        (user.EnumWindows, wintypes.BOOL, VISITOR, wintypes.LPARAM),
        (user.PeekMessageW, wintypes.BOOL, ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
         wintypes.UINT, wintypes.UINT),
        (user.DispatchMessageW, LRESULT, ctypes.POINTER(wintypes.MSG)),
        (kernel.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR),
        (gdi.CreateSolidBrush, wintypes.HANDLE, wintypes.COLORREF),
        (dwm.DwmRegisterThumbnail, ctypes.c_long, wintypes.HWND, wintypes.HWND, ctypes.POINTER(wintypes.HANDLE)),
        (dwm.DwmUnregisterThumbnail, ctypes.c_long, wintypes.HANDLE),
        (dwm.DwmQueryThumbnailSourceSize, ctypes.c_long, wintypes.HANDLE, ctypes.POINTER(Size)),
        (dwm.DwmUpdateThumbnailProperties, ctypes.c_long, wintypes.HANDLE, ctypes.POINTER(Properties))):
    function.restype, function.argtypes = result, arguments

_procedure = PROCEDURE(lambda window, message, w, l: user.DefWindowProcW(window, message, w, l))
_class = None


def exact_pixels():
    """Coordinates in real pixels on every monitor. Call once, before the first window."""
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


def windows(hidden=False):
    """(process, window, title) of every visible window, or of the hidden ones as well."""
    found = []

    def visit(window, _):
        if hidden or user.IsWindowVisible(window):
            text, process = ctypes.create_unicode_buffer(256), wintypes.DWORD()
            user.GetWindowTextW(window, text, 256)
            user.GetWindowThreadProcessId(window, ctypes.byref(process))
            found.append((process.value, window, text.value))
        return True

    user.EnumWindows(VISITOR(visit), 0)
    return found


def window(process):
    """the first visible window of a process, or None"""
    return next((w for p, w, _ in windows() if p == process), None)


def reveal(title):
    """shows the hidden window with this title behind all others, so that the game keeps the keyboard. Returns the window; None if there is none yet"""
    found = next((w for _, w, name in windows(True) if name == title), None)
    if found:
        user.SetWindowPos(found, wintypes.HWND(1), 0, 0, 0, 0, KEEP_SIZE | KEEP_PLACE | STAY_INACTIVE | SHOW)
    return found


def lift(window):
    """puts a window above all others without giving it the keyboard. Returns the function that puts it back"""
    still, before = KEEP_SIZE | KEEP_PLACE | STAY_INACTIVE, user.GetWindow(window, 3)                       # the one right above it
    user.SetWindowPos(window, wintypes.HWND(-1), 0, 0, 0, 0, still)

    def back():
        user.SetWindowPos(window, wintypes.HWND(-2), 0, 0, 0, 0, still)
        if before and not user.GetWindowLongW(before, -20) & 0x8:               # below one that is always on top it is already
            user.SetWindowPos(window, before, 0, 0, 0, 0, still)
    return back


def area(window):
    """(x, y, width, height) of a window's content on the desktop; None if there is none."""
    rect, corner = wintypes.RECT(), wintypes.POINT(0, 0)
    if not user.IsWindow(window) or user.IsIconic(window) or not user.GetClientRect(window, ctypes.byref(rect)):
        return None
    user.ClientToScreen(window, ctypes.byref(corner))
    return (corner.x, corner.y, rect.right, rect.bottom) if rect.right and rect.bottom else None


def pump():
    """Handle waiting window messages. Call it often, from the thread that made the pictures."""
    message = wintypes.MSG()
    while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
        user.DispatchMessageW(ctypes.byref(message))


def above(window, other):
    """is this window higher than the other one?"""
    while other and other != window:
        other = user.GetWindow(other, 3)                                        # the next one above it
    return other == window


class Picture:
    """One live picture of another window. The mouse goes through it to whatever is below."""

    def __init__(self, source, click_through=True):
        global _class
        instance = kernel.GetModuleHandleW(None)
        if not _class:
            _class = WindowClass(procedure=_procedure, instance=instance, name='MultiwatchPicture',
                                 background=gdi.CreateSolidBrush(0))
            if not user.RegisterClassW(ctypes.byref(_class)):
                raise ctypes.WinError(ctypes.get_last_error())
        style = TOPMOST | TOOLWINDOW | LAYERED | NOACTIVATE | (TRANSPARENT if click_through else 0)
        self.window = user.CreateWindowExW(style, 'MultiwatchPicture', 'Multiwatch picture', POPUP,
                                           0, 0, 16, 9, None, None, instance, None)
        if not self.window:
            raise ctypes.WinError(ctypes.get_last_error())
        user.SetLayeredWindowAttributes(self.window, 0, 255, 2)
        self.source, self.thumbnail, self.state = source, wintypes.HANDLE(), None
        result = dwm.DwmRegisterThumbnail(self.window, source, ctypes.byref(self.thumbnail))
        if result:
            user.DestroyWindow(self.window)
            raise ctypes.WinError(result)

    def show(self, x, y, w, h, part=None, opacity=255, over=None):
        """Put the picture at these pixels. part = (left, top, right, bottom) of the source, 0 to 1. over: the window it has to stay above"""
        state = (x, y, w, h, part, opacity)
        if state == self.state and (not over or above(self.window, over)):
            return
        size = Size()
        dwm.DwmQueryThumbnailSourceSize(self.thumbnail, ctypes.byref(size))
        left, top, right, bottom = part or (0, 0, 1, 1)
        cut = wintypes.RECT(round(left * size.w), round(top * size.h), round(right * size.w), round(bottom * size.h))
        properties = Properties(0x1F, wintypes.RECT(0, 0, w, h), cut, opacity, True, True)
        user.SetWindowPos(self.window, wintypes.HWND(-1), x, y, w, h, STAY_INACTIVE | SHOW | NO_OWNER_ORDER)
        result = dwm.DwmUpdateThumbnailProperties(self.thumbnail, ctypes.byref(properties))
        if result:
            raise ctypes.WinError(result)
        self.state = state

    def hide(self):
        if self.state:
            user.SetWindowPos(self.window, None, 0, 0, 0, 0, KEEP_SIZE | KEEP_PLACE | STAY_INACTIVE | HIDE | 0x4)
            self.state = None

    def close(self):
        dwm.DwmUnregisterThumbnail(self.thumbnail)
        user.DestroyWindow(self.window)
