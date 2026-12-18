"""Project isolation, atomic state, bounded text and conservative secret filtering."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from contextlib import contextmanager

EXCLUDED = {'.git', '.agkit', '.venv', 'venv', 'node_modules', '__pycache__',
            'dist', 'build', '.ssh', '.aws', '.kube', '.gemini'}
SECRET = re.compile(r'(?i)(api[_-]?key|token|password|secret|authorization)\s*[:=]\s*["\']?[^\s,"\'}]+')

def redact(text):
    text = re.sub(r'-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----',
                  '[REDACTED PRIVATE KEY]', text, flags=re.S)
    text = re.sub(r'\b(?:gh[pousr]_[A-Za-z0-9_]{15,}|AIza[A-Za-z0-9_-]{25,}|AKIA[A-Z0-9]{16})\b', '[REDACTED]', text)
    return SECRET.sub(lambda m: m.group(1) + '=[REDACTED]', text)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def safe_path(root, relative):
    root = Path(root).resolve()
    p = Path(relative)
    if '\\' in str(relative) or ':' in str(relative):
        raise ValueError('Ambiguous cross-platform path')
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('Expected a relative path without traversal')
    current = root
    for part in p.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Symlinks are not allowed: ' + str(relative))
    resolved = current.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError('Path escapes project')
    return resolved

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, indent=2, ensure_ascii=False)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

class Project:
    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise ValueError('Project directory does not exist')
        self.state = safe_path(self.root, '.agkit')
        self.state.mkdir(mode=0o700, exist_ok=True)
        safe_path(self.root, '.agkit/state.sqlite3')
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, spec TEXT, status TEXT, created REAL);
            CREATE TABLE IF NOT EXISTS steps(task TEXT, id TEXT, status TEXT, attempts INTEGER,
              evidence TEXT, PRIMARY KEY(task,id));
            CREATE TABLE IF NOT EXISTS events(at REAL, kind TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS cache(path TEXT PRIMARY KEY, hash TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, text TEXT, created REAL, expires REAL, fingerprint TEXT);
            CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY, spec TEXT, created REAL);
            CREATE TABLE IF NOT EXISTS slots(schedule TEXT, slot TEXT, task TEXT, PRIMARY KEY(schedule,slot));
            ''')
    @contextmanager
    def db(self):
        db = sqlite3.connect(self.state / 'state.sqlite3', timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()
    def event(self, kind, detail):
        with self.db() as db:
            db.execute('INSERT INTO events VALUES(?,?,?)', (time.time(), kind, redact(json.dumps(detail))))
    def status(self):
        with self.db() as db:
            return {name: [dict(x) for x in db.execute(sql)] for name, sql in {
                'tasks': 'SELECT id,status,created FROM tasks ORDER BY created DESC LIMIT 100',
                'schedules': 'SELECT id,spec FROM schedules',
                'events': 'SELECT * FROM events ORDER BY at DESC LIMIT 30'}.items()}

@contextmanager
def project_lock(project):
    """OS advisory lock automatically releases on crashes. No stale PID guessing."""
    path = safe_path(project.root, '.agkit/runner.lock')
    with open(path, 'a+b') as f:
        if f.tell() == 0:
            f.write(b'0')
            f.flush()
        f.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('Another AGKit runner owns this project') from exc
        try:
            yield
        finally:
            f.seek(0)
            if os.name == 'nt':
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)

def files(root, max_bytes=512_000, max_files=10000):
    count = 0
    total = 0
    for parent, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED and not Path(parent, d).is_symlink())
        for name in sorted(names):
            p = Path(parent, name)
            if p.is_symlink() or name.startswith('.env') or p.suffix.lower() in {'.pem', '.key', '.p12', '.sqlite3', '.zip', '.png', '.jpg', '.mp4'}:
                continue
            if any(x in name.lower() for x in ('credential', 'secret', 'id_rsa')):
                continue
            if p.stat().st_size > max_bytes:
                continue
            count += 1
            total += p.stat().st_size
            if count > max_files or total > 64_000_000:
                return
            yield p
