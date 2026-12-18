"""Offline diagnostics, bounded backup and safe restore utilities."""
import json
from pathlib import Path
import shutil
import socket
import time
import zipfile
from .core import EXCLUDED, atomic_json, digest, files, redact, safe_path, project_lock

def inventory(project):
    entries = [{'path': p.relative_to(project.root).as_posix(), 'bytes': p.stat().st_size} for p in files(project.root)]
    hashes = {}
    for entry in entries:
        p = project.root / entry['path']
        hashes.setdefault(digest(p.read_bytes()), []).append(entry['path'])
    disk = shutil.disk_usage(project.root)
    return {'files': entries, 'duplicates': [v for v in hashes.values() if len(v) > 1],
            'disk': {'total': disk.total, 'free': disk.free}, 'filtered': True}

def log_errors(path):
    path = Path(path)
    if path.stat().st_size > 5_000_000:
        raise ValueError('Log exceeds 5 MB; provide a smaller segment')
    lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    selected = [{'line': i + 1, 'text': redact(line)[:2000]} for i, line in enumerate(lines)
                if any(word in line.lower() for word in ('error', 'exception', 'failed', 'traceback'))]
    return {'matches': selected[:200], 'truncated': len(selected) > 200}

def health(port):
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=2):
            return {'host': '127.0.0.1', 'port': port, 'listening': True}
    except OSError:
        return {'host': '127.0.0.1', 'port': port, 'listening': False}

def backup(project, name='workspace', apply=False):
    from .runner import NAME
    if not NAME.fullmatch(name):
        raise ValueError('Invalid backup name')
    target = safe_path(project.root, '.agkit/backups/' + name + '.zip')
    paths = list(files(project.root))
    if sum(p.stat().st_size for p in paths) > 100_000_000:
        raise ValueError('Filtered backup exceeds 100 MB')
    if apply:
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            for p in paths:
                z.write(p, p.relative_to(project.root).as_posix())
    return {'applied': apply, 'archive': str(target), 'files': len(paths),
            'warning': 'Filtered source backup excludes secrets, binaries, oversized files and runtime state; not a full disaster-recovery backup.'}

def restore(project, archive, apply=False):
    changes, entries = [], []
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        if len(infos) > 10000 or sum(i.file_size for i in infos) > 100_000_000:
            raise ValueError('Archive exceeds restore limits')
        for info in infos:
            if info.is_dir():
                continue
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('Archive symlinks are forbidden')
            if any(part in EXCLUDED for part in Path(info.filename).parts):
                raise ValueError('Cannot restore runtime state through source backup')
            p = safe_path(project.root, info.filename)
            raw = z.read(info)
            if p.exists() and p.read_bytes() != raw:
                raise ValueError('Restore refuses to overwrite changed file: ' + info.filename)
            entries.append((p, raw))
            if not p.exists():
                changes.append(info.filename)
        if apply:
            with project_lock(project):
                for p, raw in entries:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    if not p.exists():
                        with p.open('xb') as f:
                            f.write(raw)
    return {'applied': apply, 'restored_missing': changes}

def dashboard(project, output='agkit-dashboard.html'):
    import html
    data = project.status()
    states = [x['status'] for x in data['tasks']]
    report = {'tasks': len(states), 'completed': states.count('completed'), 'failed': states.count('failed'),
              'token_usage': None, 'cost': None, 'recent_state': data}
    body = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>AGKit status</title><style>body{font:16px system-ui;max-width:1000px;margin:40px auto;padding:20px}pre{white-space:pre-wrap;background:#eee;padding:20px}</style><h1>AGKit status</h1><p>Local snapshot. Null means unobserved, not zero.</p><pre>' + html.escape(json.dumps(report, indent=2)) + '</pre></html>'
    path = safe_path(project.root, output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding='utf-8')
    return {'path': str(path), 'live': False}
