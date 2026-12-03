import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rooted.curriculum import LESSONS
from rooted.review import CARDS, record_activity, review_action, review_snapshot
from rooted.storage import Store


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'progress.sqlite3'
        self.store = Store(self.path)
        self.now = datetime(2026, 12, 3, 16, 0, tzinfo=timezone.utc)
        self.card_id = CARDS[0]['id']

    def tearDown(self):
        self.tmp.cleanup()

    def grade(self, rating, now=None, card_id=None):
        return review_action(self.store, {'action': 'grade', 'card_id': card_id or self.card_id,
                                        'rating': rating}, now=now or self.now)

    def test_new_learner_has_real_queue_and_no_invented_progress(self):
        snapshot = review_snapshot(self.store, now=self.now)
        self.assertEqual(snapshot['counts'], {'total': 112, 'due': 0, 'new': 112,
                                            'scheduled': 0, 'reviewed': 0})
        self.assertEqual(len(snapshot['queue']), 10)
        self.assertEqual(snapshot['queue'][0]['module'], 'fundamentals')
        self.assertEqual(snapshot['today']['unique_cards'], 0)
        self.assertEqual(snapshot['streak']['current'], 0)
        self.assertFalse(snapshot['today']['goal_met'])
        self.assertEqual(len(snapshot['week']), 7)
        self.assertEqual(snapshot['week'][-1]['date'], snapshot['today']['date'])
        self.assertTrue(all(not day['active'] for day in snapshot['week']))
        question = LESSONS[0]['questions'][0]
        self.assertEqual(snapshot['queue'][0]['answer'], question['options'][question['answer']])

    def test_priority_prefers_due_then_completed_then_visited(self):
        completed = LESSONS[10]['id']
        visited = LESSONS[8]['id']
        with self.store.edit(completed) as state:
            state['completed'] = True
        with self.store.edit(visited) as state:
            state['read'] = True
        snapshot = review_snapshot(self.store, now=self.now)
        self.assertEqual(snapshot['queue'][0]['lesson_id'], completed)
        self.assertEqual(snapshot['queue'][2]['lesson_id'], visited)
        self.grade('again')
        snapshot = review_snapshot(self.store, now=self.now + timedelta(minutes=10))
        self.assertEqual(snapshot['queue'][0]['id'], self.card_id)
        self.assertEqual(snapshot['queue'][0]['status'], 'due')

    def test_good_persists_and_is_not_due_until_its_schedule(self):
        response = self.grade('good')
        self.assertEqual(response['result']['interval_days'], 1)
        self.assertEqual(response['counts']['scheduled'], 1)
        self.assertEqual(response['today']['unique_cards'], 1)
        self.assertEqual(response['today']['reviews'], 1)
        reopened = Store(self.path)
        early = review_snapshot(reopened, now=self.now + timedelta(hours=23))
        self.assertEqual(early['counts']['due'], 0)
        due = review_snapshot(reopened, now=self.now + timedelta(days=1))
        self.assertEqual(due['counts']['due'], 1)
        response = self.grade('good', now=self.now + timedelta(days=1))
        self.assertEqual(response['result']['interval_days'], 3)

    def test_again_weak_card_and_distinct_daily_goal(self):
        response = self.grade('again')
        self.assertEqual(response['result']['interval_minutes'], 10)
        self.assertEqual(response['weak_cards'][0]['id'], self.card_id)
        self.assertEqual(response['counts']['due'], 0)
        with self.assertRaises(ValueError):
            self.grade('easy', now=self.now + timedelta(minutes=9))
        response = self.grade('hard', now=self.now + timedelta(minutes=10))
        self.assertEqual(response['today']['reviews'], 2)
        self.assertEqual(response['today']['unique_cards'], 1)
        self.assertEqual(response['weak_cards'][0]['last_rating'], 'hard')
        for card in CARDS[1:5]:
            response = self.grade('good', card_id=card['id'])
        self.assertTrue(response['today']['goal_met'])
        self.assertEqual(response['today']['unique_cards'], 5)

    def test_invalid_grade_or_settings_cannot_write_progress(self):
        for body in ({'action': 'grade', 'card_id': 'missing', 'rating': 'good'},
                     {'action': 'grade', 'card_id': self.card_id, 'rating': 'perfect'},
                     {'action': 'settings', 'daily_goal': True},
                     {'action': 'settings', 'daily_goal': 100},
                     {'action': 'settings', 'timezone': 'not/a/zone'},
                     {'action': 'settings', 'timezone': '../etc/passwd'}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                review_action(self.store, body, now=self.now)
        self.assertEqual(review_snapshot(self.store, now=self.now)['counts']['reviewed'], 0)
        self.assertEqual(review_snapshot(self.store, now=self.now)['settings']['daily_goal'], 5)
        self.assertEqual(self.store.all(), {})

    def test_timezone_setting_groups_utc_events_at_local_midnight(self):
        # 04:59 UTC is 23:59 the previous day in New York in December.
        before = datetime(2026, 12, 3, 4, 59, tzinfo=timezone.utc)
        after = datetime(2026, 12, 3, 5, 1, tzinfo=timezone.utc)
        self.grade('good', now=before)
        self.grade('good', now=after, card_id=CARDS[1]['id'])
        snapshot = review_snapshot(self.store, now=after)
        self.assertEqual(snapshot['today']['date'], '2026-12-03')
        self.assertEqual(snapshot['today']['reviews'], 1)
        self.assertEqual(snapshot['streak']['current'], 2)
        response = review_action(self.store, {'action': 'settings', 'daily_goal': 10,
                                             'timezone': 'Etc/UTC'}, now=after)
        self.assertEqual(response['today']['reviews'], 2)
        self.assertEqual(response['today']['goal'], 10)
        self.assertEqual(response['streak']['current'], 1)
        self.assertEqual(Store(self.path).all(), {})

    def test_streak_uses_earned_days_and_completion_deduplication(self):
        self.assertTrue(record_activity(self.store, 'lesson_complete', self.now, subject=LESSONS[0]['id']))
        self.assertFalse(record_activity(self.store, 'lesson_complete', self.now + timedelta(days=1), subject=LESSONS[0]['id']))
        next_day = review_snapshot(self.store, now=self.now + timedelta(days=1))
        self.assertEqual(next_day['streak']['current'], 1)
        self.assertFalse(next_day['streak']['active_today'])
        two_days = review_snapshot(self.store, now=self.now + timedelta(days=2))
        self.assertEqual(two_days['streak']['current'], 0)
        self.assertEqual(two_days['streak']['longest'], 1)
        record_activity(self.store, 'lab_complete', self.now + timedelta(days=2), subject='mission-1')
        snapshot = review_snapshot(self.store, now=self.now + timedelta(days=2))
        self.assertEqual(snapshot['streak']['current'], 1)
        self.assertEqual(snapshot['today']['lab_completions'], 1)
        self.assertEqual(snapshot['today']['unique_cards'], 0)

    def test_module_filter_and_validation(self):
        snapshot = review_snapshot(self.store, now=self.now, module='automation')
        self.assertEqual(snapshot['counts']['total'], 14)
        self.assertTrue(all(card['module'] == 'automation' for card in snapshot['queue']))
        with self.assertRaises(ValueError):
            review_snapshot(self.store, now=self.now, module='unknown')
        with self.assertRaises(ValueError):
            review_action(self.store, {'action': 'grade', 'card_id': self.card_id,
                                      'rating': 'good', 'module': 'automation'}, now=self.now)

    def test_future_activity_does_not_create_today_streak(self):
        record_activity(self.store, 'lesson_complete', self.now + timedelta(days=2), subject='future')
        snapshot = review_snapshot(self.store, now=self.now)
        self.assertEqual(snapshot['streak']['current'], 0)
        self.assertEqual(snapshot['today']['lesson_completions'], 0)

    def test_naive_datetimes_are_rejected(self):
        with self.assertRaises(ValueError):
            review_snapshot(self.store, now=datetime(2026, 12, 3))


if __name__ == '__main__':
    unittest.main()
