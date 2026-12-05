"""Persistent, self-rated recall practice for the local Rooted learner.

Cards come from the authored course questions. They are not additional tests:
learners recall the answer, reveal it, and honestly rate their recall. Scheduling
is deliberately small and explainable rather than a claim of measured mastery.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .curriculum import LESSONS, MODULES


DEFAULT_TIMEZONE = 'America/New_York'
RATINGS = ('again', 'hard', 'good', 'easy')
MODULE_IDS = {module[0] for module in MODULES}
CARDS = [
    {
        'id': f'{lesson["id"]}:q{index + 1}',
        'lesson_id': lesson['id'],
        'lesson_title': lesson['title'],
        'module': lesson['module'],
        'prompt': question['prompt'],
        'answer': question['options'][question['answer']],
        'explanation': question['explanation'],
    }
    for lesson in LESSONS
    for index, question in enumerate(lesson['questions'])
]
CARD_BY_ID = {card['id']: card for card in CARDS}


def _now(value=None):
    value = value if value is not None else datetime.now(timezone.utc)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Review time must be a timezone-aware datetime')
    return value.astimezone(timezone.utc)


def _stamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec='seconds')


def _parse(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def _zone(name):
    if not isinstance(name, str) or not name or len(name) > 100:
        raise ValueError('Choose a valid IANA timezone, such as America/New_York')
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError('Choose a valid IANA timezone, such as America/New_York') from error


def _module(module):
    if module is not None and (not isinstance(module, str) or module not in MODULE_IDS):
        raise ValueError('Unknown review module')
    return module


def _ensure(db):
    # New tables leave the existing lesson JSON records untouched.
    db.execute('''CREATE TABLE IF NOT EXISTS review_card_state (
        card_id TEXT PRIMARY KEY,
        due_at TEXT NOT NULL,
        interval_minutes INTEGER NOT NULL,
        review_count INTEGER NOT NULL,
        success_count INTEGER NOT NULL,
        lapse_count INTEGER NOT NULL,
        last_rating TEXT NOT NULL,
        last_reviewed_at TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS review_preferences (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        daily_goal INTEGER NOT NULL CHECK (daily_goal IN (5, 10, 15)),
        timezone TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS review_events (
        id INTEGER PRIMARY KEY,
        occurred_at TEXT NOT NULL,
        kind TEXT NOT NULL,
        card_id TEXT,
        rating TEXT,
        subject TEXT
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS review_events_time ON review_events(occurred_at)')
    db.execute('INSERT OR IGNORE INTO review_preferences VALUES (1, 5, ?)', (DEFAULT_TIMEZONE,))


def _states(db):
    names = ('card_id', 'due_at', 'interval_minutes', 'review_count', 'success_count',
             'lapse_count', 'last_rating', 'last_reviewed_at')
    return {
        row[0]: dict(zip(names, row))
        for row in db.execute('SELECT * FROM review_card_state')
        if row[0] in CARD_BY_ID
    }


def _card(card, state, now):
    status = 'new' if state is None else 'due' if _parse(state['due_at']) <= now else 'scheduled'
    return {
        **card,
        'status': status,
        'due_at': state['due_at'] if state else None,
        'interval_days': round(state['interval_minutes'] / 1440, 4) if state else 0,
        'interval_minutes': state['interval_minutes'] if state else 0,
        'review_count': state['review_count'] if state else 0,
        'last_rating': state['last_rating'] if state else None,
    }


def _activity_summary(events, now, settings):
    zone = _zone(settings['timezone'])
    today = now.astimezone(zone).date()
    days = {}
    for occurred_at, kind, card_id, _rating, _subject in events:
        instant = _parse(occurred_at)
        if instant > now:
            continue
        day = instant.astimezone(zone).date()
        entry = days.setdefault(day, {'reviews': 0, 'cards': set(), 'lesson_completions': 0,
                                    'lab_completions': 0})
        if kind == 'review':
            entry['reviews'] += 1
            entry['cards'].add(card_id)
        elif kind == 'lesson_complete':
            entry['lesson_completions'] += 1
        elif kind == 'lab_complete':
            entry['lab_completions'] += 1
    entry = days.get(today, {'reviews': 0, 'cards': set(), 'lesson_completions': 0,
                             'lab_completions': 0})
    active_days = sorted(days)
    longest = run = 0
    previous = None
    for day in active_days:
        run = run + 1 if previous is not None and day == previous + timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    # A yesterday streak remains available to continue today. Nothing is backfilled.
    current = 0
    cursor = today if today in days else today - timedelta(days=1)
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    history = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        item = days.get(day, {'reviews': 0, 'cards': set(), 'lesson_completions': 0,
                              'lab_completions': 0})
        history.append({
            'date': day.isoformat(), 'label': day.strftime('%a'), 'reviews': item['reviews'],
            'unique_cards': len(item['cards']),
            'lesson_completions': item['lesson_completions'],
            'lab_completions': item['lab_completions'],
            'active': day in days,
        })
    return {
        'today': {
            'date': today.isoformat(), 'reviews': entry['reviews'],
            'unique_cards': len(entry['cards']), 'goal': settings['daily_goal'],
            'goal_met': len(entry['cards']) >= settings['daily_goal'],
            'lesson_completions': entry['lesson_completions'],
            'lab_completions': entry['lab_completions'],
        },
        'streak': {'current': current, 'longest': longest, 'active_today': today in days},
        'history': history,
        'week': history,
    }


def review_snapshot(store, now=None, module=None):
    """Return a bounded due/new queue plus real activity and schedule summaries.

    Module filtering affects counts and queue only; daily activity and settings
    remain global. Due cards precede new cards. New cards from completed lessons
    precede ones from visited lessons, then untouched content in course order.
    """
    now = _now(now)
    module = _module(module)
    with closing(store.connect()) as db:
        with db:
            _ensure(db)
        daily_goal, zone = db.execute('SELECT daily_goal, timezone FROM review_preferences WHERE id=1').fetchone()
        settings = {'daily_goal': daily_goal, 'timezone': zone}
        states = _states(db)
        events = db.execute('SELECT occurred_at,kind,card_id,rating,subject FROM review_events').fetchall()
    progress = store.all()
    cards = [card for card in CARDS if module is None or card['module'] == module]
    indexed = {card['id']: i for i, card in enumerate(CARDS)}
    due = [card for card in cards if card['id'] in states and _parse(states[card['id']]['due_at']) <= now]
    due.sort(key=lambda card: (states[card['id']]['due_at'], indexed[card['id']]))
    new = [card for card in cards if card['id'] not in states]
    def priority(card):
        state = progress.get(card['lesson_id'], {})
        return (0 if state.get('completed') else 1 if state.get('read') or state.get('attempts') else 2,
                indexed[card['id']])
    new.sort(key=priority)
    available = due + new
    weak = [card for card in cards if states.get(card['id'], {}).get('last_rating') in ('again', 'hard')]
    weak.sort(key=lambda card: states[card['id']]['last_reviewed_at'], reverse=True)
    scheduled = [card for card in cards if card['id'] in states and card not in due]
    next_due = min((states[card['id']]['due_at'] for card in scheduled), default=None)
    return {
        'settings': settings,
        'module': module,
        'counts': {'total': len(cards), 'due': len(due), 'new': len(new),
                   'scheduled': len(scheduled), 'reviewed': len(cards) - len(new)},
        'queue': [_card(card, states.get(card['id']), now) for card in available[:10]],
        'weak_cards': [_card(card, states[card['id']], now) for card in weak[:5]],
        'next_due_at': next_due,
        'method': 'Self-rated recall. Again returns in 10 minutes; remembered cards return on later days. Ratings are not a measured mastery score.',
        **_activity_summary(events, now, settings),
    }


def _interval(previous, rating):
    previous_minutes = previous['interval_minutes'] if previous else 0
    successes = previous['success_count'] if previous else 0
    if rating == 'again':
        return 10, 0
    if rating == 'hard':
        minutes = max(1440, round(previous_minutes * 1.2))
    elif rating == 'good':
        minutes = 1440 if successes == 0 else max(4320, previous_minutes * 2)
    else:
        minutes = max(5760, round(previous_minutes * 2.5))
    return min(minutes, 365 * 1440), successes + 1


def _interval_label(minutes):
    if minutes < 60:
        return f'{minutes} minutes'
    if minutes % 1440 == 0:
        days = minutes // 1440
        return f'{days} day' + ('' if days == 1 else 's')
    return f'{minutes / 1440:.1f} days'


def review_action(store, body, now=None):
    """Grade a due/new recall card or update validated learner preferences."""
    now = _now(now)
    if not isinstance(body, dict):
        raise ValueError('Expected a review action object')
    module = _module(body.get('module'))
    action = body.get('action')
    result = {}
    with closing(store.connect()) as db:
        with db:
            _ensure(db)
        # Serialize checks and changes so a double click cannot grade a card twice.
        db.execute('BEGIN IMMEDIATE')
        try:
            if action == 'grade':
                card_id, rating = body.get('card_id'), body.get('rating')
                if not isinstance(card_id, str) or card_id not in CARD_BY_ID:
                    raise ValueError('Unknown recall card')
                if not isinstance(rating, str) or rating not in RATINGS:
                    raise ValueError('Rate recall as again, hard, good or easy')
                if module is not None and CARD_BY_ID[card_id]['module'] != module:
                    raise ValueError('The recall card is outside the selected module')
                previous = _states(db).get(card_id)
                if previous and _parse(previous['due_at']) > now:
                    raise ValueError('This card is scheduled for later. Review a due or new card instead.')
                minutes, successes = _interval(previous, rating)
                due_at = _stamp(now + timedelta(minutes=minutes))
                count = previous['review_count'] + 1 if previous else 1
                lapses = (previous['lapse_count'] if previous else 0) + (1 if rating == 'again' else 0)
                db.execute('''INSERT INTO review_card_state VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(card_id) DO UPDATE SET due_at=excluded.due_at,
                    interval_minutes=excluded.interval_minutes, review_count=excluded.review_count,
                    success_count=excluded.success_count, lapse_count=excluded.lapse_count,
                    last_rating=excluded.last_rating, last_reviewed_at=excluded.last_reviewed_at''',
                    (card_id, due_at, minutes, count, successes, lapses, rating, _stamp(now)))
                db.execute('INSERT INTO review_events (occurred_at,kind,card_id,rating) VALUES (?,?,?,?)',
                           (_stamp(now), 'review', card_id, rating))
                result = {'card_id': card_id, 'rating': rating, 'next_due_at': due_at,
                          'interval_minutes': minutes, 'interval_days': round(minutes / 1440, 4),
                          'next_review': 'In ' + _interval_label(minutes)}
            elif action == 'settings':
                current_goal, current_zone = db.execute('SELECT daily_goal, timezone FROM review_preferences WHERE id=1').fetchone()
                goal = body.get('daily_goal', current_goal)
                zone = body.get('timezone', current_zone)
                if type(goal) is not int or goal not in (5, 10, 15):
                    raise ValueError('Choose a daily goal of 5, 10 or 15 distinct cards')
                _zone(zone)
                db.execute('UPDATE review_preferences SET daily_goal=?,timezone=? WHERE id=1', (goal, zone))
                result = {'saved': True}
            else:
                raise ValueError('Unknown review action')
            db.commit()
        except Exception:
            db.rollback()
            raise
    return {**review_snapshot(store, now=now, module=module), 'result': result}


def record_activity(store, kind, now=None, subject=None):
    """Record an earned lesson/lab completion after its own transaction commits.

    Pass the lesson or challenge ID as subject to count an item at most once per
    learner lifetime. Reopening or repeatedly checking an earned item then does
    not manufacture an activity streak. No activity is backfilled on migration.
    """
    now = _now(now)
    if kind not in ('lesson_complete', 'lab_complete'):
        raise ValueError('Activity kind must be lesson_complete or lab_complete')
    if subject is not None and (not isinstance(subject, str) or not subject or len(subject) > 200):
        raise ValueError('Activity subject must be a short item identifier')
    with closing(store.connect()) as db:
        with db:
            _ensure(db)
        db.execute('BEGIN IMMEDIATE')
        try:
            if subject is not None and db.execute('SELECT 1 FROM review_events WHERE kind=? AND subject=?', (kind, subject)).fetchone():
                db.rollback()
                return False
            db.execute('INSERT INTO review_events (occurred_at,kind,subject) VALUES (?,?,?)',
                       (_stamp(now), kind, subject))
            db.commit()
            return True
        except Exception:
            db.rollback()
            raise
