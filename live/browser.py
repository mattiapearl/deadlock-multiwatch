"""The two pages that carry a live picture from one PC to the other (page/send.js, page/view.js), in a browser window without buttons.

Edge is part of Windows and can record a window, compress it on the graphics card and send it with little delay, so nothing has to be installed.
The pages are only served to this PC, below a secret address that changes with every start.
"""
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import picture
from game import play

HERE = Path(__file__).resolve().parent / 'page'
TYPES = {'.js': 'text/javascript', '.css': 'text/css'}
PAGE = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title><link rel="stylesheet" href="page.css"><body class="{kind}">'
        '<video autoplay muted playsinline></video><p>{text}</p><button hidden>Send the picture</button>'
        '<script src="common.js"></script><script src="{script}.js"></script></body></html>')
RULES = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src 'self' blob: mediastream:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
PLACES = ('Microsoft/Edge/Application/msedge.exe', 'Google/Chrome/Application/chrome.exe')


class Pages:
    """serves pages[name] = (script, title, text, {question: function(data)}) to this PC"""

    def __init__(self, pages):
        secret = secrets.token_urlsafe(24)

        class Handler(BaseHTTPRequestHandler):
            protocol_version, timeout, server_version, sys_version = 'HTTP/1.1', 60, 'Multiwatch', ''

            def log_message(self, *_):
                pass

            def answer(self, status, body=b'', kind='text/plain'):
                self.send_response(status)
                for name, value in (('Content-Type', f'{kind}; charset=utf-8'), ('Content-Length', len(body)), ('Cache-Control', 'no-store'), ('Referrer-Policy', 'no-referrer'),
                                    ('X-Content-Type-Options', 'nosniff'), ('Content-Security-Policy', RULES), ('Cross-Origin-Resource-Policy', 'same-origin')):
                    self.send_header(name, str(value))
                self.end_headers()
                self.wfile.write(body)

            def wanted(self):
                """(page, rest) of an address below the secret one, else None"""
                parts = self.path.split('/')
                if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}' or len(parts) != 4 or not secrets.compare_digest(parts[1].encode(), secret.encode()):
                    return None
                return (pages[parts[2]], parts[3]) if parts[2] in pages else None

            def do_GET(self):
                found = self.wanted()
                if not found:
                    return self.answer(404)
                (script, title, text, _), rest = found
                if not rest:
                    return self.answer(200, PAGE.format(title=title, text=text, script=script, kind=script).encode(), 'text/html')
                if rest not in ('page.css', 'common.js', f'{script}.js'):
                    return self.answer(404)
                self.answer(200, (HERE / rest).read_bytes(), TYPES[Path(rest).suffix])

            def do_POST(self):
                found, size = self.wanted(), self.headers.get('Content-Length', '')
                if not size.isdigit() or int(size) > 1 << 17:
                    self.close_connection = True
                    return self.answer(400)
                body = self.rfile.read(int(size))
                act = found and found[0][3].get(found[1])
                if not act or self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}':
                    return self.answer(404)
                try:
                    data = json.loads(body)
                except ValueError:
                    return self.answer(400)
                self.answer(200, json.dumps(act(data if isinstance(data, dict) else {}) or {}).encode(), 'application/json')

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *_):
                pass                                                            # a page that was closed in the middle of a question

        self.server = Server(('127.0.0.1', 0), Handler)
        self.address = f'http://127.0.0.1:{self.server.server_port}/{secret}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self, page):
        return f'{self.address}/{page}/'

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def program():
    """the browser on this PC; None if there is neither Edge nor Chrome"""
    for place in PLACES:
        for root in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
            path = Path(os.environ.get(root, ''), place)
            if os.environ.get(root) and path.is_file():
                return path


class Page:
    """One page in a window of its own, behind all others. Make it before the game starts, because a new window always takes the keyboard."""

    def __init__(self, script, title, text, size, questions, place=(0, 0), capture=None):
        """capture: the title of the window that the page may record without asking"""
        self.pages, self.profile = Pages({'page': (script, title, text, questions)}), Path(tempfile.mkdtemp(prefix='multiwatch-'))
        self.browser = subprocess.Popen(command(self.pages.url('page'), self.profile, size, place, capture),
                                        startupinfo=subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0),
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.window, late = None, time.monotonic() + 15
        while not self.window and time.monotonic() < late and self.browser.poll() is None:
            time.sleep(0.1)
            self.window = picture.reveal(title)
        if not self.window:
            self.close()
            raise play.Problem('The browser window for the pictures did not open. Please start this again.')

    def close(self):
        self.browser.terminate()
        self.browser.wait()
        self.pages.close()
        shutil.rmtree(self.profile, ignore_errors=True)


def command(url, profile, size, place=(0, 0), capture=None):
    """profile: a folder for the browser's own files, so that the user's browser and what is signed in there stay out of it"""
    return [str(program()), f'--app={url}', f'--user-data-dir={profile}', f'--window-size={size[0]},{size[1]}', f'--window-position={place[0]},{place[1]}',
            '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-extensions', '--disable-background-networking', '--disable-component-update',
            '--hide-crash-restore-bubble', '--autoplay-policy=no-user-gesture-required',
            # the window is always behind the game, and must keep drawing there
            '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling',
            '--disable-features=CalculateNativeWinOcclusion,WebRtcHideLocalIpsWithMdns,Translate',
            *([f'--auto-select-window-capture-source-by-title={capture}', '--disable-blink-features=GetDisplayMediaRequiresUserActivation'] if capture else [])]
