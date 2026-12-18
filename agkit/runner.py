"""Validated, serial DAG execution with checkpoints and explicit replay policy."""
import json
import os
import re
import signal
import subprocess
import tempfile
import time
from .core import digest, project_lock, redact, safe_path

NAME = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$')

def validate(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get('steps'), list) or not 1 <= len(spec['steps']) <= 100:
        raise ValueError('Workflow requires 1..100 steps')
    ids = []
    for step in spec['steps']:
        if not isinstance(step, dict) or not NAME.fullmatch(step.get('id', '')):
            raise ValueError('Invalid step id')
        ids.append(step['id'])
        cmd = step.get('command')
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x and '\0' not in x for x in cmd):
            raise ValueError('command must be a nonempty argv list, never a shell string')
        for field in ('depends_on', 'outputs'):
            value = step.get(field, [])
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                raise ValueError(field + ' must be a list of strings')
        if not isinstance(step.get('timeout', 60), (int, float)) or not 0 < step.get('timeout', 60) <= 3600:
            raise ValueError('Timeout must be 0..3600 seconds')
        retries = step.get('retries', 0)
        if type(retries) is not int or not 0 <= retries <= 5:
            raise ValueError('Retries must be 0..5')
        if retries and step.get('idempotent') is not True:
            raise ValueError('Retries require idempotent=true')
        for path in step.get('outputs', []) + [step.get('cwd', '.')]:
            from pathlib import PurePath
            if not isinstance(path, str) or PurePath(path).is_absolute() or '..' in PurePath(path).parts:
                raise ValueError('Unsafe workflow path')
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate step IDs')
    resolved = set()
    while len(resolved) != len(ids):
        ready = [s['id'] for s in spec['steps'] if s['id'] not in resolved and set(s.get('depends_on', [])) <= resolved]
        if not ready:
            raise ValueError('Cycle or missing dependency')
        resolved.update(ready)
    return spec

def stop_process(proc):
    if os.name == 'posix':
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    else:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, timeout=15, check=False)
    proc.wait(timeout=20)

def execute(project, step):
    cwd = safe_path(project.root, step.get('cwd', '.'))
    if not cwd.is_dir():
        return {'ok': False, 'classification': 'configuration', 'error': 'cwd missing'}
    # No parent secrets in child environment. Allow named variables only per trusted workflow.
    env = {k: v for k, v in os.environ.items() if k in {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'LANG', 'HOME', 'USERPROFILE'}}
    permitted = step.get('env_allow', [])
    if not isinstance(permitted, list) or not all(isinstance(k, str) for k in permitted):
        raise ValueError('env_allow must be names, never values')
    env.update({k: os.environ[k] for k in permitted if k in os.environ})
    started = time.monotonic()
    try:
        # Temporary output is bounded during execution, then discarded after redaction.
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen(step['command'], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT, start_new_session=os.name == 'posix')
            failure = None
            try:
                while proc.poll() is None:
                    if time.monotonic() - started > step.get('timeout', 60):
                        failure = 'timeout'
                    elif os.fstat(output.fileno()).st_size > 1_048_576:
                        failure = 'output_limit'
                    if failure:
                        stop_process(proc)
                        break
                    time.sleep(0.05)
            except BaseException:
                stop_process(proc)
                raise
            output.seek(0)
            text = redact(output.read(16000).decode('utf-8', errors='replace'))
            evidence = {'exit_code': proc.returncode, 'seconds': time.monotonic() - started,
                        'output': text, 'classification': failure or ('success' if proc.returncode == 0 else 'command_failure')}
            artifacts = {}
            for rel in step.get('outputs', []):
                path = safe_path(project.root, rel)
                if not path.is_file() or path.stat().st_size > 100_000_000:
                    evidence.update(ok=False, classification='validation_failure', missing_or_large_output=rel)
                    return evidence
                artifacts[rel] = digest(path.read_bytes())
            evidence['artifacts'] = artifacts
            evidence['ok'] = proc.returncode == 0 and failure is None
            return evidence
    except OSError as exc:
        return {'ok': False, 'classification': 'environment', 'error': redact(str(exc))}

def submit(project, spec, key=None):
    validate(spec)
    canonical = json.dumps(spec, sort_keys=True)
    task_id = key or digest(canonical.encode())[:20]
    if not NAME.fullmatch(task_id):
        raise ValueError('Invalid task key')
    with project.db() as db:
        existing = db.execute('SELECT spec FROM tasks WHERE id=?', (task_id,)).fetchone()
        if existing and existing['spec'] != canonical:
            raise ValueError('Task key already belongs to a different workflow')
        db.execute('INSERT OR IGNORE INTO tasks VALUES(?,?,?,?)', (task_id, canonical, 'pending', time.time()))
        for s in spec['steps']:
            db.execute('INSERT OR IGNORE INTO steps VALUES(?,?,?,?,?)', (task_id, s['id'], 'pending', 0, '{}'))
    project.event('submitted', {'task': task_id})
    return task_id

def run(project, task_id, apply=False, recover=False):
    with project.db() as db:
        task = db.execute('SELECT * FROM tasks WHERE id=?', (task_id,)).fetchone()
    if not task:
        raise ValueError('Unknown task')
    spec = validate(json.loads(task['spec']))
    if not apply:
        return {'task': task_id, 'status': task['status'], 'preview': spec, 'execution': 'requires --apply'}
    with project_lock(project):
        with project.db() as db:
            states = {r['id']: dict(r) for r in db.execute('SELECT * FROM steps WHERE task=?', (task_id,))}
            if task['status'] == 'paused':
                return {'task': task_id, 'status': 'paused'}
            for s in spec['steps']:
                row = states[s['id']]
                if row['status'] == 'running':
                    row['status'] = 'pending' if recover and s.get('idempotent') is True else 'blocked'
                    db.execute('UPDATE steps SET status=? WHERE task=? AND id=?', (row['status'], task_id, s['id']))
                elif row['status'] in {'failed', 'blocked'} and recover and s.get('idempotent') is True:
                    row['status'] = 'pending'
                    db.execute('UPDATE steps SET status=? WHERE task=? AND id=?', ('pending', task_id, s['id']))
                if row['status'] == 'completed':
                    artifacts = json.loads(row['evidence']).get('artifacts', {})
                    for rel, expected in artifacts.items():
                        p = safe_path(project.root, rel)
                        if not p.is_file() or digest(p.read_bytes()) != expected:
                            raise ValueError('Completed output changed: ' + rel + '; submit a new task key')
            db.execute('UPDATE tasks SET status=? WHERE id=?', ('running', task_id))
        while True:
            with project.db() as db:
                if db.execute('SELECT status FROM tasks WHERE id=?', (task_id,)).fetchone()[0] == 'paused':
                    return {'task': task_id, 'status': 'paused'}
            ready = [s for s in spec['steps'] if states[s['id']]['status'] == 'pending' and
                     all(states[d]['status'] == 'completed' for d in s.get('depends_on', []))]
            if not ready:
                break
            # Serial project writes deliberately avoid file conflicts; providers can plan separate projects.
            for s in ready:
                with project.db() as db:
                    if db.execute('SELECT status FROM tasks WHERE id=?', (task_id,)).fetchone()[0] == 'paused':
                        return {'task': task_id, 'status': 'paused'}
                row = states[s['id']]
                evidence = {}
                for attempt in range(1 + s.get('retries', 0)):
                    row['attempts'] += 1
                    with project.db() as db:
                        db.execute('UPDATE steps SET status=?,attempts=? WHERE task=? AND id=?', ('running', row['attempts'], task_id, s['id']))
                    evidence = execute(project, s)
                    if evidence['ok'] or evidence['classification'] in {'configuration', 'environment', 'validation_failure'}:
                        break
                    if attempt < s.get('retries', 0):
                        time.sleep(min(2 ** attempt, 16))
                row['status'] = 'completed' if evidence['ok'] else 'failed'
                with project.db() as db:
                    db.execute('UPDATE steps SET status=?,evidence=? WHERE task=? AND id=?', (row['status'], json.dumps(evidence), task_id, s['id']))
                project.event('step_finished', {'task': task_id, 'step': s['id'], 'status': row['status']})
        statuses = [r['status'] for r in states.values()]
        status = ('completed' if all(x == 'completed' for x in statuses) else
                  'partial' if 'completed' in statuses else 'failed' if 'failed' in statuses else 'blocked')
        with project.db() as db:
            db.execute("UPDATE steps SET status='blocked' WHERE task=? AND status='pending'", (task_id,))
            db.execute('UPDATE tasks SET status=? WHERE id=?', (status, task_id))
            rows = [dict(r) for r in db.execute('SELECT * FROM steps WHERE task=?', (task_id,))]
        return {'task': task_id, 'status': status, 'steps': rows}

def pause(project, task_id, paused=True):
    with project.db() as db:
        row = db.execute('SELECT status FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row:
            raise ValueError('Unknown task')
        if row['status'] == 'completed':
            raise ValueError('Completed task cannot be paused')
        db.execute('UPDATE tasks SET status=? WHERE id=?', ('paused' if paused else 'pending', task_id))
    return {'task': task_id, 'status': 'paused' if paused else 'pending'}
