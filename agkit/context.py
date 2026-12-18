"""Bounded lexical retrieval; deliberately not presented as semantic embeddings."""
import json
import re
import time
from .core import files, digest, redact

def select(project, query, budget=12000):
    if budget < 128 or budget > 1_000_000:
        raise ValueError('Character budget must be between 128 and 1000000')
    terms = set(re.findall(r'[\w-]+', query.lower()))
    candidates, seen, hits, scanned = [], set(), 0, 0
    with project.db() as db:
        live = []
        for path in files(project.root):
            rel = path.relative_to(project.root).as_posix()
            raw = path.read_bytes()
            if b'\0' in raw:
                continue
            try:
                text = raw.decode('utf-8')
            except UnicodeDecodeError:
                continue
            scanned += len(raw)
            h = digest(raw)
            live.append(rel)
            cached = db.execute('SELECT hash,text FROM cache WHERE path=?', (rel,)).fetchone()
            if cached and cached['hash'] == h:
                text = cached['text']
                hits += 1
            else:
                text = redact(text)
                db.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)', (rel, h, text))
            if h in seen:
                continue
            seen.add(h)
            lines = text.splitlines(keepends=True)
            for start in range(0, len(lines), 60):
                chunk = ''.join(lines[start:start + 60])
                words = set(re.findall(r'[\w-]+', chunk.lower()))
                score = len(terms & words) + 3 * sum(t in rel.lower() for t in terms)
                if score:
                    candidates.append((score, rel, start + 1, chunk))
        for row in db.execute('SELECT path FROM cache').fetchall():
            if row['path'] not in live:
                db.execute('DELETE FROM cache WHERE path=?', (row['path'],))
    selected, used = [], 0
    for score, rel, line, chunk in sorted(candidates, key=lambda x: (-x[0], x[1], x[2])):
        header = f'\n--- {rel}:{line} ---\n'
        remaining = budget - used - len(header)
        if remaining <= 0:
            break
        part = header + chunk[:remaining]
        selected.append(part)
        used += len(part)
    return {'context': ''.join(selected), 'characters': used, 'scanned_bytes': scanned,
            'cache_hits': hits, 'files': len(live), 'token_usage': None,
            'method': 'lexical chunks; character budget, not measured tokens'}

def benchmark(project, query, budget=12000):
    runs = []
    for _ in range(2):
        start = time.perf_counter()
        result = select(project, query, budget)
        runs.append({'seconds': time.perf_counter() - start, **{k: v for k, v in result.items() if k != 'context'}})
    return {'runs': runs, 'model_calls': 0, 'measured_token_savings': None,
            'note': 'Cold/warm filesystem state is uncontrolled. Do not infer model quality or token savings.'}

def remember(project, text, days=30):
    if not 1 <= days <= 365:
        raise ValueError('Retention must be 1..365 days')
    text = redact(text)[:16000]
    fingerprint = digest('\n'.join(p.relative_to(project.root).as_posix() + digest(p.read_bytes()) for p in files(project.root)).encode())
    key = digest(text.encode())[:16]
    with project.db() as db:
        db.execute('DELETE FROM notes WHERE expires < ?', (time.time(),))
        db.execute('INSERT OR REPLACE INTO notes VALUES(?,?,?,?,?)', (key, text, time.time(), time.time() + days * 86400, fingerprint))
    return {'id': key, 'expires_in_days': days}

def recall(project, query):
    fingerprint = digest('\n'.join(p.relative_to(project.root).as_posix() + digest(p.read_bytes()) for p in files(project.root)).encode())
    with project.db() as db:
        db.execute('DELETE FROM notes WHERE expires < ?', (time.time(),))
        rows = db.execute('SELECT * FROM notes WHERE text LIKE ? LIMIT 50', ('%' + query + '%',)).fetchall()
    return [{**dict(r), 'stale': r['fingerprint'] != fingerprint} for r in rows]
