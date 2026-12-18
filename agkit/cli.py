"""Unified CLI. JSON output and explicit mutation flags for reviewable changes."""
import argparse
import json
from pathlib import Path
import sys
from .core import Project, redact
from . import context, install, integrations, models, runner, schedule, utilities

def parser():
    p = argparse.ArgumentParser(prog='agkit', description='Independent local toolkit for Antigravity. Python 3.11+.')
    p.add_argument('--project', default='.', help='Project root; state lives in .agkit/')
    sub = p.add_subparsers(dest='command', required=True)
    for command in ['install', 'update']:
        s = sub.add_parser(command, help='Preview or apply packaged skills and rules')
        s.add_argument('--profile', choices=['minimal', 'standard', 'full', 'custom'], default='standard')
        s.add_argument('--skills', nargs='*')
        s.add_argument('--apply', action='store_true')
    s = sub.add_parser('uninstall'); s.add_argument('--apply', action='store_true')
    s = sub.add_parser('rollback'); s.add_argument('--apply', action='store_true')
    for command in ['doctor', 'status', 'validate']:
        sub.add_parser(command)
    s = sub.add_parser('skills'); ss = s.add_subparsers(dest='action', required=True)
    ss.add_parser('list')
    for action in ['install', 'enable', 'disable']:
        a = ss.add_parser(action); a.add_argument('name'); a.add_argument('--apply', action='store_true')
    for command in ['optimize', 'benchmark']:
        s = sub.add_parser(command); s.add_argument('query'); s.add_argument('--budget', type=int, default=12000)
    s = sub.add_parser('workflow'); ss = s.add_subparsers(dest='action', required=True)
    for action in ['run', 'validate']:
        a = ss.add_parser(action); a.add_argument('file')
        if action == 'run':
            a.add_argument('--key'); a.add_argument('--apply', action='store_true')
    s = sub.add_parser('task'); ss = s.add_subparsers(dest='action', required=True)
    for action in ['resume', 'pause']:
        a = ss.add_parser(action); a.add_argument('id'); a.add_argument('--apply', action='store_true')
        if action == 'resume':
            a.add_argument('--recover', action='store_true', help='Replay interrupted/failed idempotent steps only')
    s = sub.add_parser('automation'); ss = s.add_subparsers(dest='action', required=True)
    a = ss.add_parser('create'); a.add_argument('file'); a.add_argument('--apply', action='store_true')
    ss.add_parser('list')
    a = ss.add_parser('tick'); a.add_argument('--apply', action='store_true')
    s = sub.add_parser('cache'); s.add_argument('action', choices=['clean']); s.add_argument('--apply', action='store_true')
    s = sub.add_parser('backup'); s.add_argument('--name', default='workspace'); s.add_argument('--apply', action='store_true')
    s = sub.add_parser('restore'); s.add_argument('archive'); s.add_argument('--apply', action='store_true')
    s = sub.add_parser('memory'); ss = s.add_subparsers(dest='action', required=True)
    a = ss.add_parser('add'); a.add_argument('text'); a.add_argument('--days', type=int, default=30)
    a = ss.add_parser('search'); a.add_argument('query')
    s = sub.add_parser('model'); ss = s.add_subparsers(dest='action', required=True)
    a = ss.add_parser('route'); a.add_argument('config'); a.add_argument('--complexity', default='simple'); a.add_argument('--characters', type=int, default=0)
    a = ss.add_parser('generate'); a.add_argument('model'); a.add_argument('prompt_file'); a.add_argument('--apply', action='store_true')
    s = sub.add_parser('utility'); ss = s.add_subparsers(dest='action', required=True)
    ss.add_parser('inventory')
    a = ss.add_parser('logs'); a.add_argument('file')
    a = ss.add_parser('health'); a.add_argument('port', type=int)
    s = sub.add_parser('mcp'); s.add_argument('action', choices=['validate']); s.add_argument('file')
    s = sub.add_parser('dashboard'); s.add_argument('--output', default='agkit-dashboard.html')
    return p

def load(path):
    p = Path(path)
    if p.stat().st_size > 2_000_000:
        raise ValueError('Configuration exceeds 2 MB')
    return json.loads(p.read_text(encoding='utf-8'))

def dispatch(a):
    project = Project(a.project)
    c = a.command
    if c in {'install', 'update'}: return install.install(project, a.profile, a.skills, a.apply)
    if c == 'rollback': return install.rollback(project, a.apply)
    if c == 'uninstall': return install.uninstall(project, a.apply)
    if c == 'doctor': return install.doctor(project)
    if c == 'status': return project.status()
    if c == 'validate': return install.validate_assets()
    if c == 'skills':
        if a.action == 'list': return {'skills': install.skill_list()}
        if a.name not in install.skill_list(): raise ValueError('Unknown skill')
        if a.action == 'disable': return install.uninstall(project, a.apply, a.name)
        return install.install(project, 'custom', [a.name], a.apply)
    if c == 'optimize': return context.select(project, a.query, a.budget)
    if c == 'benchmark': return context.benchmark(project, a.query, a.budget)
    if c == 'workflow':
        spec = runner.validate(load(a.file))
        if a.action == 'validate': return {'ok': True, 'steps': len(spec['steps'])}
        key = runner.submit(project, spec, a.key)
        return runner.run(project, key, a.apply)
    if c == 'task':
        if a.action == 'pause':
            return runner.pause(project, a.id) if a.apply else {'preview': 'pause', 'task': a.id}
        if a.apply:
            with project.db() as db:
                row = db.execute('SELECT status FROM tasks WHERE id=?', (a.id,)).fetchone()
            if row and row['status'] == 'paused': runner.pause(project, a.id, False)
        return runner.run(project, a.id, a.apply, a.recover)
    if c == 'automation':
        if a.action == 'create': return schedule.create(project, load(a.file), a.apply)
        if a.action == 'list': return project.status()['schedules']
        return schedule.tick(project, a.apply)
    if c == 'cache':
        with project.db() as db:
            count = db.execute('SELECT count(*) FROM cache').fetchone()[0]
            if a.apply: db.execute('DELETE FROM cache')
        return {'applied': a.apply, 'entries': count}
    if c == 'backup': return utilities.backup(project, a.name, a.apply)
    if c == 'restore': return utilities.restore(project, a.archive, a.apply)
    if c == 'memory':
        return context.remember(project, a.text, a.days) if a.action == 'add' else context.recall(project, a.query)
    if c == 'model':
        if a.action == 'route': return models.route(load(a.config), a.complexity, a.characters)
        return models.generate(load(a.model), Path(a.prompt_file).read_text(encoding='utf-8'), a.apply)
    if c == 'utility':
        if a.action == 'inventory': return utilities.inventory(project)
        if a.action == 'logs': return utilities.log_errors(a.file)
        return utilities.health(a.port)
    if c == 'mcp': return integrations.validate(load(a.file))
    if c == 'dashboard': return utilities.dashboard(project, a.output)
    raise ValueError('Unknown command')

def main(argv=None):
    try:
        result = dispatch(parser().parse_args(argv))
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if isinstance(result, dict) and (result.get('ok') is False or result.get('status') in {'failed', 'partial', 'blocked'}):
            return 1
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'status': 'error', 'error': redact(str(exc))}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(json.dumps({'status': 'interrupted', 'note': 'Running step is checkpointed; inspect before recovery.'}), file=sys.stderr)
        return 130
