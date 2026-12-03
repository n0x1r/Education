import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import URLError

from rooted.assistant import assistant_snapshot, assistant_action, MAX_HISTORY
from rooted.challenges import lab_action, labs_snapshot
from rooted.curriculum import LESSONS, BY_ID
from rooted.storage import Store


class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'progress.sqlite3'
        self.store = Store(self.path)
        self.environment = patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': '',
                                                   'ROOTED_OLLAMA_URL': ''})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.directory.cleanup()

    def ask(self, message, **context):
        return assistant_action(self.store, {'action': 'ask', 'message': message, **context})

    def test_default_is_honest_offline_and_never_uses_network(self):
        with patch('rooted.assistant.urlrequest.build_opener', side_effect=AssertionError('network')):
            snapshot = assistant_snapshot(self.store)
            response = self.ask('What is the difference between a terminal and a shell?')
        self.assertEqual(snapshot['mode'], 'course-coach')
        self.assertIn('Deterministic', snapshot['description'])
        self.assertIn('terminal', response['reply']['text'])
        self.assertIn('shell', response['reply']['text'])
        self.assertEqual(response['reply']['sources'][0]['lesson_id'], 'fundamentals-shell-terminal')
        self.assertEqual(response['reply']['provider'], 'course-coach')
        self.assertEqual(len(response['history']), 2)

    def test_comparisons_are_grounded_and_not_fabricated_diagnostics(self):
        for message, expected, lesson_id in (
            ('How do hashing and encryption differ?', 'not encryption', 'security-crypto'),
            ('Compare TCP vs UDP', 'not encrypted by default', 'networking-transport'),
            ('Authentication vs authorization', 'which actions', 'security-authentication'),
            ('Compare absolute and relative paths', 'working directory', 'fundamentals-paths'),
        ):
            with self.subTest(message=message):
                reply = self.ask(message)['reply']
                self.assertIn(expected, reply['text'])
                self.assertEqual(reply['sources'][0]['lesson_id'], lesson_id)
                self.assertIn(lesson_id, BY_ID)

    def test_command_breakdown_decodes_flags_and_provides_read_only_verification(self):
        reply = self.ask('Explain chmod 640 notes.txt and how I can verify it.')['reply']
        self.assertIn('owner: read, write', reply['text'])
        self.assertIn('group: read', reply['text'])
        self.assertIn('other: no permission bits', reply['text'])
        self.assertEqual(reply['commands'][0]['command'], 'stat notes.txt')
        self.assertIn('not executed', reply['text'])
        grep = self.ask('What does `grep -in error logs/app.log` do?')['reply']
        self.assertIn('ignore case; show input line numbers', grep['text'])
        quoted = self.ask('Explain `cat "my notes.txt"`')['reply']
        self.assertIn('my notes.txt', quoted['text'])
        self.assertIn('quoted text stays grouped', quoted['text'])
        self.ask('What is `   `?')  # A whitespace code span is not an executable lookup.
        pipeline = self.ask('Explain `grep ERROR logs/app.log | ls -lah`')['reply']
        self.assertIn('use a detailed listing; include names beginning with a dot; use human-readable sizes', pipeline['text'])


    def test_command_errors_and_unknown_topic_stay_within_course_limits(self):
        reply = self.ask('Explain cat "unterminated')['reply']
        self.assertIn('unmatched quote', reply['text'])
        reply = self.ask('Prove the Riemann hypothesis')['reply']
        self.assertIn('not have enough course evidence', reply['text'])
        self.assertTrue(reply['suggestions'])
        reply = self.ask('I am stuck')['reply']
        self.assertIn('need its context', reply['text'])

    def test_study_plan_uses_saved_completion_and_unique_card_goal(self):
        with self.store.edit(LESSONS[0]['id']) as state:
            state['completed'] = True
        reply = self.ask('What should I study next?')['reply']
        self.assertIn('1 of 56', reply['text'])
        self.assertIn(LESSONS[1]['title'], reply['text'])
        self.assertIn('distinct cards', reply['text'])
        self.assertIn('not proof', reply['text'])

    def test_mission_nudges_inspect_failed_outcome_without_changing_lab(self):
        lab_action(self.store, {'action': 'command', 'mission_id': 'streams', 'command': 'cat nonexistent.txt'})
        before = labs_snapshot(self.store)['states']['streams']
        first = self.ask('I am stuck; give a nudge', mission_id='streams')['reply']
        second = self.ask('Give the next hint', mission_id='streams')['reply']
        third = self.ask('Give me the next nudge', mission_id='streams')['reply']
        after = labs_snapshot(self.store)['states']['streams']
        self.assertEqual([first['nudge_level'], second['nudge_level'], third['nudge_level']], [1, 2, 3])
        self.assertIn('no such regular file', first['text'])
        self.assertIn('Save exactly', first['text'])
        self.assertEqual(after, before)
        self.assertEqual(first['sources'][0]['href'], '#/labs/streams')
        self.assertIn('grep ERROR', third['text'])

    def test_lesson_context_uses_next_task_and_preserves_notes(self):
        lid = LESSONS[0]['id']
        with self.store.edit(lid) as state:
            state['notes'] = 'PRIVATE-NOTE-NEVER-SEND'
        before = self.store.get(lid)
        reply = self.ask('I am stuck in this lesson', lesson_id=lid)['reply']
        self.assertIn(LESSONS[0]['tasks'][0]['instruction'], reply['text'])
        self.assertNotIn('PRIVATE-NOTE', reply['text'])
        self.assertEqual(self.store.get(lid), before)

    def test_history_is_bounded_persistent_and_clear_preserves_course(self):
        lid = LESSONS[0]['id']
        with self.store.edit(lid) as state:
            state['notes'] = 'keep me'
        for _ in range(MAX_HISTORY // 2 + 2):
            self.ask('Compare TCP and UDP')
        snapshot = assistant_snapshot(Store(self.path))
        self.assertEqual(len(snapshot['history']), MAX_HISTORY)
        self.assertEqual(snapshot['history'][0]['role'], 'user')
        self.assertEqual(snapshot['history'][-1]['role'], 'assistant')
        cleared = assistant_action(self.store, {'action': 'clear'})
        self.assertEqual(cleared['history'], [])
        self.assertEqual(self.store.get(lid)['notes'], 'keep me')

    def test_deictic_followups_keep_trusted_topic_and_new_topic_overrides(self):
        self.ask('What is the difference between a terminal and a shell?')
        simple = self.ask('Can you explain that more simply?')['reply']
        self.assertTrue(simple['followup'])
        self.assertEqual(simple['sources'][0]['lesson_id'], 'fundamentals-shell-terminal')
        self.assertIn('window', simple['text'])
        example = self.ask('Give me another example')['reply']
        self.assertEqual(example['sources'][0]['lesson_id'], 'fundamentals-shell-terminal')
        self.assertIn('ls -lah', example['text'])
        explicit = self.ask('Compare TCP and UDP')['reply']
        self.assertEqual(explicit['sources'][0]['lesson_id'], 'networking-transport')
        self.assertNotIn('followup', explicit)
        next_followup = self.ask('Can you explain that more simply?')['reply']
        self.assertEqual(next_followup['sources'][0]['lesson_id'], 'networking-transport')
        self.assertIn('TCP', next_followup['text'])

    def test_clear_removes_followup_context(self):
        self.ask('Compare terminal and shell')
        assistant_action(self.store, {'action': 'clear'})
        followup = self.ask('Give me another example')['reply']
        self.assertEqual(followup['sources'], [])
        self.assertIn('need a topic', followup['text'])
        self.assertNotIn('fundamentals-shell-terminal', json.dumps(followup))

    def test_followup_local_ai_uses_derived_context_not_past_chat_text(self):
        self.ask('Compare terminal and shell. PRIVATE-HISTORY-NEVER-SEND')
        captured = {}
        class Opener:
            def open(self, request, timeout):
                captured['payload'] = json.loads(request.data)
                return io.BytesIO(json.dumps({'message': {'content': 'A simpler explanation of the selected terminal and shell lesson.'}}).encode())
        with patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                     'ROOTED_OLLAMA_URL': 'http://localhost:11434'}), \
             patch('rooted.assistant.urlrequest.build_opener', return_value=Opener()):
            response = self.ask('Can you explain that more simply?')
        self.assertEqual(response['reply']['provider'], 'local-ai')
        payload = captured['payload']
        self.assertEqual(len(payload['messages']), 2)
        self.assertEqual(payload['messages'][1]['content'], 'Can you explain that more simply?')
        self.assertIn('Terminal, shell and command', payload['messages'][0]['content'])
        self.assertNotIn('PRIVATE-HISTORY', json.dumps(payload))

    def test_input_validation(self):
        for body in (
            {'action': 'ask', 'message': ''}, {'action': 'ask', 'message': ' '},
            {'action': 'ask', 'message': 'a' * 2001}, {'action': 'ask', 'message': 'hi\x00'},
            {'action': 'ask', 'message': 'help', 'lesson_id': 'unknown'},
            {'action': 'ask', 'message': 'help', 'mission_id': []}, {'action': 'run', 'message': 'ls'},
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                assistant_action(self.store, body)
        self.assertEqual(assistant_snapshot(self.store)['history'], [])

    def test_nonloopback_model_endpoint_is_rejected_without_network(self):
        for endpoint in ('https://example.com', 'http://192.168.1.5:11434',
                         'http://localhost.evil.example:11434', 'file:///etc/passwd',
                         'http://user:password@127.0.0.1:11434', 'http://127.0.0.1:11434/api/chat'):
            with self.subTest(endpoint=endpoint), patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                                                         'ROOTED_OLLAMA_URL': endpoint}), \
                 patch('rooted.assistant.urlrequest.build_opener', side_effect=AssertionError('network')):
                snapshot = assistant_snapshot(self.store)
                reply = self.ask('Compare TCP and UDP')['reply']
                self.assertEqual(snapshot['mode'], 'course-coach')
                self.assertTrue(snapshot['config_error'])
                self.assertIn('configuration is invalid', reply['text'])

    def test_local_model_request_is_bounded_and_omits_notes_and_history(self):
        lid = LESSONS[0]['id']
        with self.store.edit(lid) as state:
            state['notes'] = 'PRIVATE-NOTE-NEVER-SEND'
        self.ask('My old message contains PRIVATE-CHAT-NEVER-SEND')
        captured = {}
        class Opener:
            def open(self, request, timeout):
                captured['request'] = request
                captured['timeout'] = timeout
                return io.BytesIO(json.dumps({'message': {'content': 'A terminal receives text; a shell interprets commands. [1]'}}).encode())
        with patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                     'ROOTED_OLLAMA_URL': 'http://127.0.0.1:11434'}), \
             patch('rooted.assistant.urlrequest.build_opener', return_value=Opener()):
            result = self.ask('Compare terminal and shell', lesson_id=lid)
        self.assertEqual(result['mode'], 'local-ai')
        self.assertEqual(result['reply']['provider'], 'local-ai')
        self.assertIn('generated', result['reply']['text'])
        request = captured['request']
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, 'http://127.0.0.1:11434/api/chat')
        self.assertEqual(len(payload['messages']), 2)
        self.assertEqual(payload['messages'][1]['content'], 'Compare terminal and shell')
        self.assertNotIn('PRIVATE-NOTE', request.data.decode())
        self.assertNotIn('PRIVATE-CHAT', request.data.decode())
        self.assertLessEqual(len(request.data), 24000)
        self.assertEqual(captured['timeout'], 8)
        self.assertFalse(payload['stream'])

    def test_local_model_failure_falls_back_honestly(self):
        class FailingOpener:
            def open(self, request, timeout):
                raise URLError('not running')
        with patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                     'ROOTED_OLLAMA_URL': 'http://[::1]:11434'}), \
             patch('rooted.assistant.urlrequest.build_opener', return_value=FailingOpener()):
            result = self.ask('Compare TCP and UDP')
        self.assertEqual(result['mode'], 'local-ai')
        self.assertEqual(result['reply']['provider'], 'course-coach')
        self.assertTrue(result['reply']['fallback_reason'])
        self.assertIn('offline course-coach answer', result['reply']['text'])
        self.assertTrue(result['reply']['sources'])

    def test_oversized_model_response_falls_back(self):
        class BigOpener:
            def open(self, request, timeout):
                return io.BytesIO(b'x' * 65537)
        with patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                     'ROOTED_OLLAMA_URL': 'http://localhost:11434'}), \
             patch('rooted.assistant.urlrequest.build_opener', return_value=BigOpener()):
            result = self.ask('Compare TCP and UDP')
        self.assertEqual(result['reply']['provider'], 'course-coach')
        self.assertTrue(result['reply']['fallback_reason'])

    def test_clear_while_answer_is_pending_does_not_resurrect_history(self):
        started, release = threading.Event(), threading.Event()
        results = []
        def delayed(*args):
            started.set()
            release.wait(timeout=3)
            return 'Delayed local answer'
        def ask():
            results.append(self.ask('Compare terminal and shell'))
        with patch.dict(os.environ, {'ROOTED_OLLAMA_MODEL': 'test-model',
                                     'ROOTED_OLLAMA_URL': 'http://localhost:11434'}), \
             patch('rooted.assistant._local_ai', side_effect=delayed):
            thread = threading.Thread(target=ask)
            thread.start()
            self.assertTrue(started.wait(timeout=3))
            assistant_action(self.store, {'action': 'clear'})
            release.set()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertTrue(results[0]['reply']['interrupted'])
        self.assertEqual(assistant_snapshot(self.store)['history'], [])


if __name__ == '__main__':
    unittest.main()
