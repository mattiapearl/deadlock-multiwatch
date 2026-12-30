"""Capture the replay test window by process ID. No desktop or title matching."""
import argparse
import ctypes
from ctypes import wintypes as w
from io import BytesIO
from pathlib import Path
import subprocess
import time

from PIL import Image

HELPER = Path(__file__).resolve().parents[2] / 'build/panel-check/snapshot.exe'


def window(pid):
    user = ctypes.windll.user32
    user.SetThreadDpiAwarenessContext.argtypes = [w.HANDLE]
    user.SetThreadDpiAwarenessContext.restype = w.HANDLE
    previous = user.SetThreadDpiAwarenessContext(-4)  # physical pixels on each monitor
    if not previous:
        raise ctypes.WinError()
    matches = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(handle, _):
        hwnd = w.HWND(handle)
        owner = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd):
            rect = w.RECT()
            user.GetWindowRect(hwnd, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            if width >= 640 and height >= 400:
                matches.append((handle, width, height))
        return True

    try:
        user.EnumWindows(visit, 0)
    finally:
        user.SetThreadDpiAwarenessContext(previous)
    if len(matches) != 1:
        raise RuntimeError(f'Expected one visible game window for PID {pid}, found {len(matches)}')
    return matches[0]


def validate(data):
    with Image.open(BytesIO(data)) as frame:
        # Only check the frame as a whole. A uniform inset is a valid result.
        if all(high - low < 6 for low, high in frame.getextrema()[:3]):
            raise ValueError('Uniform capture, check the window and capture session')
        return frame.size


def capture(pid, path, *, region=None):
    if not HELPER.is_file():
        raise FileNotFoundError('Run tests/panorama_probe/compile_capture.bat first')
    for attempt in range(3):
        handle, width, height = window(pid)
        args = [str(HELPER), str(pid), str(handle)]
        if region:
            args.extend(map(str, region))
        result = subprocess.run(args, capture_output=True, timeout=4)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors='replace').strip())
        try:
            size = validate(result.stdout)
        except ValueError:
            if attempt == 2:
                raise
            time.sleep(.08)
            continue
        if size != (tuple(region[2:]) if region else (width, height)):
            raise ValueError(f'Unexpected frame size {size} for {width}x{height} window')
        with path.open('xb') as f:
            f.write(result.stdout)
        return size


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int, help='PID of the isolated replay test')
    parser.add_argument('path', type=Path, help='New PNG file')
    parser.add_argument('--region', type=int, nargs=4, metavar=('LEFT', 'TOP', 'WIDTH', 'HEIGHT'))
    print(capture(**vars(parser.parse_args())))
