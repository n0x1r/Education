import concurrent.futures
import json
import http.cookiejar
import mimetypes
from collections import Counter
import time
import traceback
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import urlsplit, parse_qs

from rooted import android_bridge as bridge
from rooted.curriculum import LESSONS
from rooted.app import Handler


class AndroidBridgeTests(unittest.TestCase):
    def setUp(self):
        bridge.stop()
        self.directory = tempfile.TemporaryDirectory()
        self.private = Path(self.directory.name) / 'files'
        self.private.mkdir()
        # Never allow developer proxy environment variables to affect tests.
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urlrequest.build_opener(urlrequest.ProxyHandler({}), urlrequest.HTTPCookieProcessor(self.cookies))

    def tearDown(self):
        bridge.stop()
        self.directory.cleanup()

    def base_url(self, url):
        return urlsplit(url)._replace(query='', fragment='').geturl()

    def bootstrap(self, url):
        with self.opener.open(url, timeout=3) as response:
            self.assertEqual(response.geturl(), self.base_url(url))
            self.assertEqual(response.status, 200)

    def get_json(self, url, path):
        self.bootstrap(url)
        with self.opener.open(self.base_url(url) + path, timeout=3) as response:
            return json.load(response)

    def post(self, url, path, body, origin=None):
        self.bootstrap(url)
        base = self.base_url(url)
        request = urlrequest.Request(base + path, data=json.dumps(body).encode('utf-8'),
                                     headers={'Content-Type': 'application/json',
                                              'X-Rooted-Client': '1',
                                              'Origin': origin or base.rstrip('/')}, method='POST')
        with self.opener.open(request, timeout=3) as response:
            return json.load(response)

    def test_start_returns_ready_loopback_url_and_expected_private_database(self):
        with patch('rooted.app.webbrowser.open', side_effect=AssertionError('no browser launch')):
            url = bridge.start(str(self.private))
        parts = urlsplit(url)
        self.assertEqual(parts.hostname, '127.0.0.1')
        self.assertGreater(parts.port, 0)
        self.assertEqual(parts.path, '/')
        self.assertGreaterEqual(len(parse_qs(parts.query)['android_session'][0]), 40)
        self.assertNotIn('android_session', bridge.status()['url'])
        self.assertTrue(bridge.status()['running'])
        self.assertEqual(bridge.status()['database_path'], str(self.private / 'rooted' / 'progress.sqlite3'))
        self.assertTrue((self.private / 'rooted' / 'progress.sqlite3').is_file())
        self.assertEqual(len(self.get_json(url, 'api/course')['lessons']), 56)
        self.assertEqual(len(self.get_json(url, 'api/labs')['missions']), 9)
        self.assertEqual(self.get_json(url, 'api/review')['settings']['daily_goal'], 5)
        self.assertEqual(self.get_json(url, 'api/assistant')['mode'], 'course-coach')

    def test_concurrent_start_reuses_one_listener_and_thread(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            urls = list(executor.map(lambda _: bridge.start(str(self.private)), range(16)))
        self.assertEqual(len(set(urls)), 1)
        self.assertEqual(sum(thread.name == 'RootedAndroidHTTP' for thread in threading.enumerate()), 1)
        self.assertEqual(bridge.start(str(self.private / '..' / 'files')), urls[0])

    def test_stop_and_restart_restore_notes_review_and_mission_state(self):
        url = bridge.start(str(self.private))
        lid = LESSONS[0]['id']
        self.post(url, 'api/lesson/' + lid, {'action': 'note', 'notes': 'Android notes: café, Linux 🐧'})
        self.post(url, 'api/review', {'action': 'settings', 'daily_goal': 10, 'timezone': 'UTC'})
        self.post(url, 'api/labs', {'action': 'command', 'mission_id': 'playground', 'command': 'touch android-test.txt'})
        port = urlsplit(url).port
        bridge.stop()
        self.assertFalse(bridge.status()['running'])
        with socket.socket() as connection:
            connection.settimeout(0.5)
            self.assertNotEqual(connection.connect_ex(('127.0.0.1', port)), 0)
        restarted = bridge.start(str(self.private))
        self.assertEqual(self.get_json(restarted, 'api/lesson/' + lid)['notes'], 'Android notes: café, Linux 🐧')
        self.assertEqual(self.get_json(restarted, 'api/review')['settings']['daily_goal'], 10)
        files = self.get_json(restarted, 'api/labs')['states']['playground']['files']
        self.assertTrue(any(file['path'].endswith('/android-test.txt') for file in files))

    def test_assets_have_browser_compatible_mime_types_without_host_mime_database(self):
        url = bridge.start(str(self.private))
        self.bootstrap(url)
        # Construct the standard-library built-in MIME map without reading OS files.
        with patch('mimetypes.inited', True):
            builtins_only = mimetypes.MimeTypes()
        with patch('mimetypes._db', builtins_only), patch('mimetypes.inited', True):
            for path, expected in (('', 'text/html'), ('style.css', 'text/css'),
                                   ('app.js', 'javascript'), ('premium.js', 'javascript')):
                with self.subTest(path=path), self.opener.open(self.base_url(url) + path, timeout=3) as response:
                    self.assertIn(expected, response.headers['Content-Type'])
                    self.assertTrue(response.read(100))
        self.assertEqual(len(self.get_json(url, 'api/reference')['commands']), 104)
        with self.opener.open(self.base_url(url) + 'api/practice-pack', timeout=3) as response:
            self.assertEqual(response.read(2), b'PK')

    def test_origin_checks_remain_enforced_for_webview_requests(self):
        url = bridge.start(str(self.private))
        lid = LESSONS[0]['id']
        accepted = self.post(url, 'api/lesson/' + lid, {'action': 'read'})
        self.assertTrue(accepted['state']['read'])
        with self.assertRaises(urlerror.HTTPError) as caught:
            self.post(url, 'api/lesson/' + lid, {'action': 'note', 'notes': 'wrong origin'},
                      origin='https://unrelated.example')
        self.assertEqual(caught.exception.code, 403)
        self.assertEqual(self.get_json(url, 'api/lesson/' + lid)['notes'], '')

    def test_invalid_private_paths_are_rejected_without_starting_service(self):
        existing_file = Path(self.directory.name) / 'file.txt'
        existing_file.write_text('a file, not a directory')
        for value in ('', ' ', '\x00', 'relative/path', None, str(existing_file)):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError)):
                bridge.start(value)
            self.assertFalse(bridge.status()['running'])

    def test_different_directory_cannot_silently_switch_running_learner(self):
        url = bridge.start(str(self.private))
        with self.assertRaises(ValueError):
            bridge.start(str(Path(self.directory.name) / 'other-files'))
        self.assertEqual(bridge.status()['url'], self.base_url(url))
        bridge.stop()
        self.assertTrue(bridge.start(str(Path(self.directory.name) / 'other-files')))

    def test_failed_readiness_closes_listener_and_allows_a_clean_retry(self):
        captured = []
        real_create = bridge.create_server
        def capture(*args, **kwargs):
            server = real_create(*args, **kwargs)
            captured.append(server)
            return server
        with patch('rooted.android_bridge.create_server', side_effect=capture), \
             patch('rooted.android_bridge._wait_ready', side_effect=RuntimeError('review data unavailable')):
            with self.assertRaisesRegex(RuntimeError, 'review data unavailable'):
                bridge.start(str(self.private))
        self.assertFalse(bridge.status()['running'])
        self.assertEqual(captured[0].socket.fileno(), -1)
        self.assertTrue(bridge.start(str(self.private)))

    def test_session_cookie_is_required_and_bootstrap_removes_secret_from_url(self):
        launch = bridge.start(str(self.private))
        base = self.base_url(launch)
        anonymous = urlrequest.build_opener(urlrequest.ProxyHandler({}))
        for path in ('', 'app.js', 'api/course', 'api/labs', 'api/review', 'api/export'):
            with self.subTest(path=path), self.assertRaises(urlerror.HTTPError) as caught:
                anonymous.open(base + path, timeout=3)
            self.assertEqual(caught.exception.code, 403)
        token = parse_qs(urlsplit(launch).query)['android_session'][0]
        post = urlrequest.Request(base + 'api/lesson/' + LESSONS[0]['id'],
                                 data=b'{"action":"read"}',
                                 headers={'Content-Type': 'application/json', 'X-Rooted-Client': '1',
                                          'Origin': base.rstrip('/')}, method='POST')
        with self.assertRaises(urlerror.HTTPError) as caught:
            anonymous.open(post, timeout=3)
        self.assertEqual(caught.exception.code, 403)
        self.bootstrap(launch)
        cookie = next(cookie for cookie in self.cookies if cookie.name == bridge.COOKIE_NAME)
        self.assertEqual(cookie.value, token)
        self.assertEqual(cookie.path, '/')
        self.assertIn('HttpOnly', cookie._rest)
        self.assertEqual(cookie._rest.get('SameSite'), 'Strict')
        with self.opener.open(base + 'api/course', timeout=3) as response:
            self.assertEqual(response.status, 200)
        for path in ('api/course?android_session=' + token,
                     '?android_session=wrong', '?android_session=' + token + '&android_session=' + token):
            with self.subTest(path=path), self.assertRaises(urlerror.HTTPError) as caught:
                self.opener.open(base + path, timeout=3)
            self.assertEqual(caught.exception.code, 403)

    def test_old_cookie_is_invalid_after_process_service_restart(self):
        launch = bridge.start(str(self.private))
        self.bootstrap(launch)
        old_token = parse_qs(urlsplit(launch).query)['android_session'][0]
        bridge.stop()
        new_launch = bridge.start(str(self.private))
        new_token = parse_qs(urlsplit(new_launch).query)['android_session'][0]
        self.assertNotEqual(old_token, new_token)
        request = urlrequest.Request(self.base_url(new_launch) + 'api/course',
                                     headers={'Cookie': f'{bridge.COOKIE_NAME}={old_token}'})
        anonymous = urlrequest.build_opener(urlrequest.ProxyHandler({}))
        with self.assertRaises(urlerror.HTTPError) as caught:
            anonymous.open(request, timeout=3)
        self.assertEqual(caught.exception.code, 403)
        self.bootstrap(new_launch)
        with self.opener.open(self.base_url(new_launch) + 'api/course', timeout=3) as response:
            self.assertEqual(response.status, 200)

    def test_unavailable_timezone_data_is_reported_before_start_returns_url(self):
        with patch('rooted.review._zone', side_effect=ValueError('Timezone data unavailable')):
            with self.assertRaisesRegex(RuntimeError, 'Timezone data unavailable'):
                bridge.start(str(self.private))
        self.assertFalse(bridge.status()['running'])
        self.assertTrue(bridge.start(str(self.private)))

    def test_slow_final_probe_uses_remaining_budget_without_overlapping_calls(self):
        calls = Counter()
        real_get = Handler.do_GET
        def slow_review(handler):
            if handler.path in ('/api/course', '/api/labs', '/api/review'):
                calls[handler.path] += 1
            if handler.path == '/api/review':
                # Longer than the former five-second per-request cap. A second
                # request would repeat costly initialization on a slow emulator.
                time.sleep(5.2)
            return real_get(handler)
        with patch.object(Handler, 'do_GET', slow_review), \
             patch('rooted.android_bridge._STARTUP_TIMEOUT', 12.0):
            launch = bridge.start(str(self.private))
        self.assertTrue(bridge.status()['running'])
        self.assertTrue(launch.startswith('http://127.0.0.1:'))
        self.assertEqual(calls, {'/api/course': 1, '/api/labs': 1, '/api/review': 1})

    def test_transient_final_probe_retry_preserves_completed_checks(self):
        class RunningThread:
            def is_alive(self):
                return True
        class Server:
            android_session_token = 'test-session-value'
        calls = Counter()
        def transient(opener, base, path, remaining, token):
            calls[path] += 1
            if path == 'api/review' and calls[path] == 1:
                raise TimeoutError('Temporary scheduling delay')
            return {'lessons': [1]} if path == 'api/course' else {'missions': [1]} if path == 'api/labs' else {'settings': {}}
        with patch('rooted.android_bridge._read_ready', side_effect=transient):
            bridge._wait_ready(Server(), RunningThread(), 'http://127.0.0.1:1/')
        self.assertEqual(calls, {'api/course': 1, 'api/labs': 1, 'api/review': 2})

    def test_timeout_identifies_stage_and_type_without_exposing_exception_text(self):
        class RunningThread:
            def is_alive(self):
                return True
        class Server:
            android_session_token = 'private-bootstrap-value'
        def never_ready(opener, base, path, remaining, token):
            if path == 'api/course':
                return {'lessons': [1]}
            if path == 'api/labs':
                return {'missions': [1]}
            raise TimeoutError('http://private-address/?android_session=private-bootstrap-value')
        with patch('rooted.android_bridge._read_ready', side_effect=never_ready), \
             patch('rooted.android_bridge._STARTUP_TIMEOUT', 0.1):
            try:
                bridge._wait_ready(Server(), RunningThread(), 'http://127.0.0.1:1/')
                self.fail('Expected a startup timeout')
            except RuntimeError as error:
                message = str(error)
                diagnostic = ''.join(traceback.format_exception(type(error), error, error.__traceback__))
        self.assertIn('api/review', message)
        self.assertIn('TimeoutError', message)
        self.assertNotIn('private-address', diagnostic)
        self.assertNotIn('private-bootstrap-value', diagnostic)
        self.assertNotIn('android_session', diagnostic)

    def test_stop_is_idempotent_and_keeps_database(self):
        bridge.stop()
        bridge.start(str(self.private))
        database = Path(bridge.status()['database_path'])
        bridge.stop()
        bridge.stop()
        self.assertTrue(database.is_file())
        self.assertEqual(bridge.status(), {'running': False, 'url': None,
                                           'data_dir': None, 'database_path': None})


if __name__ == '__main__':
    unittest.main()
