"""One-shot scheduler ticks, timezone-aware wall-clock slots, durable deduplication."""
from datetime import datetime, timedelta, timezone
import json
import re
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .core import digest
from .runner import NAME, submit, validate, run

def validate_schedule(spec):
    if not NAME.fullmatch(spec.get('id', '')):
        raise ValueError('Invalid schedule id')
    try:
        ZoneInfo(spec['timezone'])
    except (KeyError, ZoneInfoNotFoundError) as exc:
        raise ValueError('Valid IANA timezone required; Windows may need pip install tzdata') from exc
    kind = spec.get('kind', 'daily')
    if kind not in {'once', 'daily', 'weekly', 'monthly'}:
        raise ValueError('Schedule kind must be once/daily/weekly/monthly')
    if kind == 'once':
        stamp = datetime.fromisoformat(spec['at'])
        if stamp.tzinfo is None:
            raise ValueError('One-time timestamp requires an offset')
    else:
        times = spec.get('times', [])
        if not times or not all(isinstance(t, str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', t) for t in times):
            raise ValueError('times must contain HH:MM values')
        if kind == 'weekly' and (not spec.get('weekdays') or not all(type(x) is int and 0 <= x <= 6 for x in spec['weekdays'])):
            raise ValueError('weekdays must contain integers 0 (Monday)..6')
        if kind == 'monthly' and (not spec.get('days') or not all(type(x) is int and 1 <= x <= 31 for x in spec['days'])):
            raise ValueError('days must contain integers 1..31')
    if type(spec.get('grace_minutes', 60)) is not int or not 0 <= spec.get('grace_minutes', 60) <= 10080:
        raise ValueError('grace_minutes must be 0..10080')
    validate(spec['workflow'])
    return spec

def create(project, spec, apply=False):
    validate_schedule(spec)
    if apply:
        with project.db() as db:
            if db.execute('SELECT 1 FROM schedules WHERE id=?', (spec['id'],)).fetchone():
                raise ValueError('Schedule already exists; choose a new id')
            db.execute('INSERT INTO schedules VALUES(?,?,?)', (spec['id'], json.dumps(spec), time.time()))
    return {'applied': apply, 'schedule': spec}

def due_slots(spec, now):
    if now.tzinfo is None:
        raise ValueError('now must have timezone')
    tz = ZoneInfo(spec['timezone'])
    local = now.astimezone(tz)
    grace = timedelta(minutes=spec.get('grace_minutes', 60))
    candidates = []
    if spec.get('kind') == 'once':
        candidates = [datetime.fromisoformat(spec['at'])]
    else:
        for delta in range(8):
            day = local.date() - timedelta(days=delta)
            if spec.get('kind') == 'weekly' and day.weekday() not in spec['weekdays']:
                continue
            if spec.get('kind') == 'monthly' and day.day not in spec['days']:
                continue
            for clock in sorted(set(spec['times'])):
                h, m = map(int, clock.split(':'))
                candidate = datetime(day.year, day.month, day.day, h, m, tzinfo=tz, fold=0)
                # Skip nonexistent DST wall-clock times; fall-back executes first occurrence only.
                if candidate.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != candidate.replace(tzinfo=None):
                    continue
                candidates.append(candidate)
    return [x.astimezone(timezone.utc).isoformat() for x in sorted(candidates)
            if timedelta(0) <= now.astimezone(timezone.utc) - x.astimezone(timezone.utc) <= grace]

def tick(project, apply=False, now=None):
    now = now or datetime.now(timezone.utc)
    with project.db() as db:
        schedules = [dict(r) for r in db.execute('SELECT * FROM schedules')]
    results = []
    for row in schedules:
        spec = validate_schedule(json.loads(row['spec']))
        for slot in due_slots(spec, now):
            if datetime.fromisoformat(slot).timestamp() < row['created']:
                continue
            key = 's-' + digest((spec['id'] + slot).encode())[:24]
            if not apply:
                results.append({'schedule': spec['id'], 'slot': slot, 'task': key})
                continue
            submit(project, spec['workflow'], key=key)
            with project.db() as db:
                db.execute('INSERT OR IGNORE INTO slots VALUES(?,?,?)', (spec['id'], slot, key))
            # Same task id on every tick: successful steps never replay. Interrupted steps block.
            results.append(run(project, key, apply=True))
    return {'applied': apply, 'due': results}
