"""Chaquopy entry point for Rooted's application-private loopback service.

Java/Kotlin calls ``start(context.filesDir.absolutePath)`` on a worker thread,
then loads the returned one-time bootstrap URL in its WebView. The URL contains
a process-session secret: do not log or persist it. A redirect installs an HttpOnly
cookie and removes the secret from the visible SPA URL. Data lives at
``<filesDir>/rooted/progress.sqlite3`` and remains across service restarts.
The package must be extracted by Chaquopy (``extractPackages('rooted')``) so
packaged HTML, JavaScript, CSS and reference files have real filesystem paths.
No browser, terminal program, model download or host command is launched here.
"""
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
import hmac
import secrets
import json
from pathlib import Path
import threading
import time
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import parse_qs, urlsplit

from .app import Handler, create_server

_LOCK = threading.RLock()
_SERVER = None
_THREAD = None
_DATA_DIR = None
_URL = None
_BASE_URL = None
# First launch extracts the Python runtime and initializes the learner database.
# Allow slower Android devices time to schedule the HTTP and startup threads.
_STARTUP_TIMEOUT = 30.0


COOKIE_NAME = 'RootedAndroidSession'


class AndroidHandler(Handler):
    """Cookie-protected transport for this process's native WebView only."""
    def log_message(self, format, *args):
        # Bootstrap URLs contain a secret. Do not log request paths, even if a
        # future native caller enables the desktop server's verbose option.
        pass

    def _token_matches(self, candidate):
        expected = self.server.android_session_token
        return isinstance(candidate, str) and len(candidate) <= 200 and hmac.compare_digest(
            candidate.encode('utf-8'), expected.encode('ascii'))

    def _query(self):
        try:
            parsed = urlsplit(self.path)
            return parsed, parse_qs(parsed.query, keep_blank_values=True, max_num_fields=20)
        except ValueError:
            return None, None

    def _cookie_authorized(self):
        parsed, query = self._query()
        if parsed is None or 'android_session' in query:
            return False
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except CookieError:
            return False
        item = cookie.get(COOKIE_NAME)
        return item is not None and self._token_matches(item.value)

    def _bootstrap(self):
        parsed, query = self._query()
        if parsed is None or 'android_session' not in query:
            return False
        values = query['android_session']
        if parsed.path != '/' or len(values) != 1 or not self._token_matches(values[0]):
            self.send({'error': 'The Android application session is not authorized'}, HTTPStatus.FORBIDDEN)
            return True
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header('Location', '/')
        self.send_header('Set-Cookie', f'{COOKIE_NAME}={self.server.android_session_token}; HttpOnly; SameSite=Strict; Path=/')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Length', '0')
        self.end_headers()
        return True

    def do_GET(self):
        if self._bootstrap():
            return
        if not self._cookie_authorized():
            return self.send({'error': 'Open Rooted through the Android application to start a session'}, HTTPStatus.FORBIDDEN)
        return super().do_GET()

    def do_HEAD(self):
        return self.do_GET()

    def do_POST(self):
        if not self._cookie_authorized():
            return self.send({'error': 'The Android application session is not authorized'}, HTTPStatus.FORBIDDEN)
        return super().do_POST()


def _private_directory(data_dir):
    if not isinstance(data_dir, str) or not data_dir.strip() or '\x00' in data_dir:
        raise ValueError('Pass the absolute Android application files directory')
    path = Path(data_dir)
    if not path.is_absolute():
        raise ValueError('The application files directory must be absolute')
    path = path.resolve()
    if path.exists() and not path.is_dir():
        raise ValueError('The application files path must be a directory')
    application = path / 'rooted'
    application.mkdir(parents=True, exist_ok=True)
    return application.resolve()


def _read_ready(opener, base_url, path, remaining, token):
    request = urlrequest.Request(base_url + path.lstrip('/'), headers={'Cookie': f'{COOKIE_NAME}={token}'}, method='GET')
    if remaining <= 0:
        raise TimeoutError('The startup deadline has passed')
    # One slow emulator request may consume most of startup. A shorter per-call
    # cap would abandon it and enqueue overlapping expensive SQLite/API work.
    with opener.open(request, timeout=remaining) as response:
        if response.status != HTTPStatus.OK:
            raise RuntimeError(f'The local application returned HTTP {response.status} during startup')
        payload = response.read(512_001)
    if not payload or len(payload) > 512_000:
        raise RuntimeError('The local application returned an invalid startup response')
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise RuntimeError('The local application returned an invalid startup response')
    return value


def _wait_ready(server, thread, base_url):
    # Disable environment proxy configuration: readiness must stay on loopback.
    opener = urlrequest.build_opener(urlrequest.ProxyHandler({}))
    deadline = time.monotonic() + _STARTUP_TIMEOUT
    last_error = None
    probes = (('api/course', 'lessons'), ('api/labs', 'missions'), ('api/review', 'settings'))
    for path, expected in probes:
        # A completed probe stays completed. Retrying a slow final review check
        # must not reserialize course data or reopen lab databases on every pass.
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                kind = type(last_error).__name__ if last_error is not None else 'TimeoutError'
                # Native PyException.toString may omit Python causes. Include
                # only a fixed endpoint and exception class, never request URLs,
                # cookies, exception messages or the session bootstrap token.
                raise RuntimeError(
                    f'The local application did not become ready within {_STARTUP_TIMEOUT:g} seconds '
                    f'(last check: {path}; {kind})') from None
            if not thread.is_alive():
                raise RuntimeError(f'The local application stopped before startup check {path} completed')
            try:
                value = _read_ready(opener, base_url, path, remaining, server.android_session_token)
                if expected not in value or (expected != 'settings' and not value[expected]):
                    raise RuntimeError('The local application did not provide the expected startup data')
                break
            except urlerror.HTTPError as error:
                # A listening socket with a broken review API would leave Today
                # unusable. These fixed local endpoints provide bounded errors.
                detail = error.read(1024).decode('utf-8', errors='replace')
                raise RuntimeError(f'The local application failed startup check {path}: {detail}') from None
            except (OSError, urlerror.URLError, ValueError, RuntimeError) as error:
                last_error = error
                time.sleep(min(0.05, max(0, deadline - time.monotonic())))


def _close(server, thread):
    if server is None:
        return
    # serve_forever must be active before shutdown: calling it for an unstarted
    # or already exited serve thread can wait indefinitely in BaseServer.
    if thread is not None and thread.is_alive():
        if thread is threading.current_thread():
            # Native callers use a separate thread; avoid self-join if a future
            # caller invokes cleanup inside the server loop itself.
            threading.Thread(target=server.shutdown, daemon=True).start()
        else:
            server.shutdown()
            thread.join(timeout=2.0)
    server.server_close()


def start(data_dir):
    """Start once per process and return a ready loopback bootstrap URL.

    The URL includes a random session token; never log or persist it. The native
    WebView opens it once to receive its session cookie and redirect to /.

    Repeated/concurrent calls with the same canonical private directory reuse the
    same listener. A different directory while running is rejected rather than
    silently switching a learner's database. Call ``stop()`` before switching.
    Run this from a native worker thread: first startup includes a bounded HTTP
    health check for the actual course, lab and timezone-dependent review APIs.
    """
    global _SERVER, _THREAD, _DATA_DIR, _URL, _BASE_URL
    directory = _private_directory(data_dir)
    with _LOCK:
        if _SERVER is not None and _THREAD is not None and _THREAD.is_alive():
            if directory != _DATA_DIR:
                raise ValueError('Rooted is already running with a different private data directory')
            return _URL
        if _SERVER is not None:
            _close(_SERVER, _THREAD)
            _SERVER = _THREAD = _DATA_DIR = _URL = _BASE_URL = None
        server = None
        thread = None
        try:
            server = create_server(host='127.0.0.1', port=0, data_dir=directory)
            server.android_session_token = secrets.token_urlsafe(32)
            server.RequestHandlerClass = AndroidHandler
            server.daemon_threads = True
            server.block_on_close = False
            base_url = f'http://127.0.0.1:{server.server_port}/'
            thread = threading.Thread(target=server.serve_forever,
                                      kwargs={'poll_interval': 0.1},
                                      name='RootedAndroidHTTP', daemon=True)
            thread.start()
            _wait_ready(server, thread, base_url)
        except Exception:
            _close(server, thread)
            raise
        _SERVER, _THREAD, _DATA_DIR, _BASE_URL = server, thread, directory, base_url
        _URL = base_url + '?android_session=' + server.android_session_token
        return _URL


def stop():
    """Best-effort service cleanup; never deletes the learner's SQLite files."""
    global _SERVER, _THREAD, _DATA_DIR, _URL, _BASE_URL
    with _LOCK:
        server, thread = _SERVER, _THREAD
        _SERVER = _THREAD = _DATA_DIR = _URL = _BASE_URL = None
        _close(server, thread)


def status():
    """Return small lifecycle diagnostics without probing devices or networks."""
    with _LOCK:
        running = _SERVER is not None and _THREAD is not None and _THREAD.is_alive()
        return {'running': running, 'url': _BASE_URL if running else None,
                'data_dir': str(_DATA_DIR) if _DATA_DIR is not None else None,
                'database_path': str(_DATA_DIR / 'progress.sqlite3') if _DATA_DIR is not None else None}
