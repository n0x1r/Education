"""Exercise the installed Python app through a real Android debug WebView.

Requires adb, a running API 35 emulator, and websocket-client==1.8.0 on the
test host. It uses CDP directly so no browser download emulation is involved.
Only synthetic notes are written. Bootstrap URLs and cookies are never logged.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib import request
from urllib.parse import urlsplit

import websocket


APP = 'io.github.n0x1r.rooted.debug'
ACTIVITY = APP + '/io.github.n0x1r.rooted.MainActivity'
NOTE = 'Offline Android smoke note: café, Linux 🐧'
PORT = 9222
OPENER = request.build_opener(request.ProxyHandler({}))


class SmokeError(RuntimeError):
    pass


class JavaScriptUnavailable(SmokeError):
    """A navigation may briefly replace the page's execution context."""


def adb(*args: str, timeout: float = 20, binary: bool = False) -> str | bytes:
    result = subprocess.run(['adb', *args], capture_output=True, timeout=timeout)
    if result.returncode:
        # Never include command output: Android/WebView diagnostics may contain
        # the process-local bootstrap URL or session cookie.
        raise SmokeError('An Android device command failed')
    return result.stdout if binary else result.stdout.decode('utf-8', errors='replace').strip()


class WebView:
    def __init__(self, url: str, deadline: float):
        self.connection = websocket.create_connection(
            url, timeout=min(5, max(0.1, deadline - time.monotonic())),
            suppress_origin=True)
        self.next_id = 0
        self.deadline = deadline

    def close(self):
        self.connection.close()

    def evaluate(self, expression: str):
        self.next_id += 1
        message_id = self.next_id
        self.connection.send(json.dumps({
            'id': message_id, 'method': 'Runtime.evaluate',
            'params': {'expression': expression, 'awaitPromise': True, 'returnByValue': True},
        }))
        call_deadline = min(self.deadline, time.monotonic() + 15)
        while time.monotonic() < call_deadline:
            self.connection.settimeout(min(1, max(0.1, call_deadline - time.monotonic())))
            try:
                message = json.loads(self.connection.recv())
            except (socket.timeout, websocket.WebSocketTimeoutException):
                continue
            if message.get('id') != message_id:
                continue
            result = message.get('result', {})
            if message.get('error'):
                detail = str(message['error'].get('message', '')).lower()
                if 'context' in detail or ('target' in detail and ('closed' in detail or 'navigat' in detail)):
                    raise JavaScriptUnavailable('The WebView is replacing its page context')
                raise SmokeError('A WebView protocol check failed')
            if result.get('exceptionDetails'):
                raise SmokeError('A WebView JavaScript check failed')
            return result.get('result', {}).get('value')
        raise SmokeError('The WebView did not answer its device check')


def wait_for(description, predicate, deadline):
    while time.monotonic() < deadline:
        try:
            if predicate():
                print('PASS:', description, flush=True)
                return
        except JavaScriptUnavailable:
            # Native bootstrap navigation and hash-route rendering may swap
            # contexts between discovery and the first DOM check.
            pass
        time.sleep(0.25)
    raise SmokeError(description + ' did not complete before the device deadline')


def committed_target(item):
    """Wait past about:blank and the one-time token-bearing bootstrap URL."""
    if item.get('type') != 'page' or not item.get('webSocketDebuggerUrl'):
        return False
    try:
        url = urlsplit(item.get('url', ''))
        return (url.scheme == 'http' and url.hostname == '127.0.0.1'
                and url.port is not None and 1 <= url.port <= 65535
                and url.username is None and url.password is None
                and url.path == '/' and not url.query)
    except (ValueError, TypeError):
        return False


def connect_webview(deadline):
    while time.monotonic() < deadline:
        try:
            pid = str(adb('shell', 'pidof', APP)).split()[0]
            adb('forward', f'tcp:{PORT}', f'localabstract:webview_devtools_remote_{pid}')
            with OPENER.open(f'http://127.0.0.1:{PORT}/json/list', timeout=2) as response:
                targets = json.load(response)
            target = next((item for item in targets if committed_target(item)), None)
            if target:
                return WebView(target['webSocketDebuggerUrl'], deadline)
        except (OSError, ValueError, IndexError, StopIteration, SmokeError,
                websocket.WebSocketException):
            pass
        time.sleep(0.25)
    raise SmokeError('The Android app did not expose its debug WebView in time')


def launch(deadline):
    adb('shell', 'am', 'start', '-n', ACTIVITY)
    while time.monotonic() < deadline:
        view = connect_webview(deadline)
        try:
            wait_for('Rendered offline course interface', lambda: view.evaluate("""
                Boolean(document.querySelector('#sidebar .brand') &&
                        document.querySelector('#main h1') &&
                        document.visibilityState === 'visible')
            """), deadline)
            return view
        except (OSError, websocket.WebSocketException):
            # WebView can replace its provisional DevTools target on the first
            # navigation. Rediscover it within the same startup deadline. Real
            # JavaScript exceptions still fail immediately and retain artifacts.
            try:
                view.close()
            except (OSError, websocket.WebSocketException):
                pass
            time.sleep(0.25)
    raise SmokeError('The Android WebView did not finish its initial navigation')


def lesson_view(view, lesson_id, deadline):
    view.evaluate('location.hash=' + json.dumps(f'#/lesson/{lesson_id}/learn'))
    wait_for('Rendered lesson and editable notebook', lambda: view.evaluate(
        "Boolean(document.querySelector('#lesson-notes') && document.querySelector('[data-save-note]'))"),
        deadline)


def capture(artifacts):
    try:
        (artifacts / 'android-screen.png').write_bytes(adb('exec-out', 'screencap', '-p', binary=True))
    except (OSError, subprocess.SubprocessError, SmokeError):
        pass
    try:
        log = str(adb('logcat', '-d', '-v', 'brief', '-s',
                      'RootedStartup:E', 'AndroidRuntime:E', 'chromium:E', 'python.stderr:E'))
        log = re.sub(r'(?i)(android_session|RootedAndroidSession)=[^\s;&\"\'?#]+', r'\1=[redacted]', log)
        log = re.sub(r'(?i)(Cookie:)[^\r\n]+', r'\1 [redacted]', log)
        (artifacts / 'android-native-logcat.txt').write_text(log, encoding='utf-8')
    except (OSError, subprocess.SubprocessError, SmokeError):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--artifacts', type=Path, default=Path('android-device-results'))
    args = parser.parse_args()
    args.artifacts.mkdir(parents=True, exist_ok=True)
    if not args.apk.is_file():
        raise SmokeError('The compiled debug APK is missing')
    os.environ['NO_PROXY'] = '127.0.0.1,localhost'
    os.environ['no_proxy'] = '127.0.0.1,localhost'
    view = None
    try:
        adb('install', '-r', str(args.apk.resolve()), timeout=60)
        adb('logcat', '-c')
        adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'enable')
        adb('shell', 'svc', 'wifi', 'disable')
        adb('shell', 'svc', 'data', 'disable')
        if adb('shell', 'settings', 'get', 'global', 'airplane_mode_on') != '1':
            raise SmokeError('Android airplane mode was not enabled')
        print('PASS: Device radios disabled for offline checks', flush=True)
        deadline = time.monotonic() + 120
        view = launch(deadline)
        details = view.evaluate("""(async () => {
            const data = await Promise.all(['course', 'review', 'labs'].map(
                path => fetch('/api/' + path).then(response => {
                    if (!response.ok) throw new Error('Local API unavailable');
                    return response.json();
                })));
            return {
                lessons: data[0].lessons.length, lesson: data[0].lessons[0].id,
                review: typeof data[1].settings.daily_goal === 'number',
                missions: data[2].missions.length,
                bridge: ['saveFile', 'copyText', 'printPage'].every(
                    name => typeof window.RootedAndroid?.[name] === 'function')
            };
        })()""")
        if not (details and details.get('lessons') == 56 and details.get('missions') == 9
                and details.get('review') and details.get('bridge')):
            raise SmokeError('Course, review, labs or native bridge check failed')
        print('PASS: 56 lessons, review, nine lab workspaces and native bridge available offline', flush=True)
        lesson_id = details['lesson']
        lesson_view(view, lesson_id, deadline)
        view.evaluate("""(() => {
            const note = document.querySelector('#lesson-notes');
            note.value = """ + json.dumps(NOTE) + """;
            note.dispatchEvent(new Event('input', {bubbles: true}));
            document.querySelector('[data-save-note]').click();
            return true;
        })()""")
        wait_for('Saved Unicode note from the lesson interface', lambda: view.evaluate(
            "fetch('/api/lesson/' + " + json.dumps(lesson_id) + ").then(r => r.json()).then(v => v.notes === "
            + json.dumps(NOTE) + ')'), deadline)
        view.close()
        view = None
        adb('shell', 'am', 'force-stop', APP)
        adb('forward', '--remove', f'tcp:{PORT}')
        view = launch(deadline)
        lesson_view(view, lesson_id, deadline)
        if not view.evaluate("document.querySelector('#lesson-notes').value === " + json.dumps(NOTE)):
            raise SmokeError('The saved note was not restored after Android process restart')
        print('PASS: Note restored after Android force-stop and relaunch', flush=True)
        (args.artifacts / 'result.txt').write_text(
            'PASS: Offline native startup, rendered course/lesson UI, all 56 lessons, '
            'review/lab APIs, native bridge and Unicode note persistence after process restart.\n')
    finally:
        capture(args.artifacts)
        if view is not None:
            try:
                view.close()
            except (OSError, websocket.WebSocketException):
                pass
        try:
            adb('forward', '--remove', f'tcp:{PORT}')
        except (OSError, subprocess.SubprocessError, SmokeError):
            pass
        try:
            adb('shell', 'am', 'force-stop', APP)
        except (OSError, subprocess.SubprocessError, SmokeError):
            pass


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Keep CI failure reporting useful without exposing arbitrary CDP/ADB
        # exception text which can include private process URLs or cookies.
        detail = str(error) if isinstance(error, SmokeError) else type(error).__name__
        print('FAIL:', detail, file=sys.stderr)
        raise SystemExit(1)
