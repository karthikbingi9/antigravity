"""Manifest-owned installation. Refuse unmanaged collisions and preserve user edits."""
import json
from pathlib import Path
import re
import shutil
import sys
from .core import atomic_json, digest, project_lock, safe_path

ASSETS = Path(__file__).parent / 'assets'

def skill_list():
    return sorted(p.parent.name for p in (ASSETS / 'skills').glob('*/SKILL.md'))

def validate_assets():
    errors = []
    for name in skill_list():
        text = (ASSETS / 'skills' / name / 'SKILL.md').read_text(encoding='utf-8')
        if not text.startswith('---\n') or f'\nname: {name}\n' not in text or '\ndescription: ' not in text:
            errors.append(name + ': invalid metadata')
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', name) or len(name) > 64:
            errors.append(name + ': invalid name')
        for section in ('Inputs', 'Procedure', 'Outputs', 'Dependencies', 'Example', 'Recovery', 'Security', 'Validation'):
            if '## ' + section not in text:
                errors.append(name + ': missing ' + section)
        if len(text.encode()) > 24000:
            errors.append(name + ': exceeds preload budget')
    if not skill_list():
        errors.append('No skills packaged')
    return {'ok': not errors, 'skills': len(skill_list()), 'errors': errors}

def install(project, profile='standard', names=None, apply=False):
    profiles = {'minimal': ['repo-audit', 'debug-repair'],
                'standard': ['repo-audit', 'debug-repair', 'test-design', 'secure-review', 'context-budget', 'workflow-automation'],
                'full': skill_list(), 'custom': names or []}
    if profile not in profiles:
        raise ValueError('Unknown profile')
    chosen = profiles[profile]
    if not chosen or not set(chosen) <= set(skill_list()):
        raise ValueError('Select valid skills; use skills list')
    targets = {}
    for name in chosen:
        for source in (ASSETS / 'skills' / name).rglob('*'):
            if source.is_file():
                targets['.agents/skills/' + name + '/' + source.relative_to(ASSETS / 'skills' / name).as_posix()] = source.read_bytes()
    for source in (ASSETS / 'rules').glob('*.md'):
        targets['.agents/rules/' + source.name] = source.read_bytes()
    manifest_path = safe_path(project.root, '.agkit/install.json')
    with project_lock(project):
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'files': {}}
        changes = []
        for rel, content in targets.items():
            path = safe_path(project.root, rel)
            if path.exists():
                current = digest(path.read_bytes())
                if rel not in manifest['files'] or current != manifest['files'][rel]:
                    raise ValueError('Unmanaged or edited file; preserve it before installation: ' + rel)
            if not path.exists() or digest(path.read_bytes()) != digest(content):
                changes.append(rel)
        if apply:
            # Persistent pre-update snapshot, including an absent-file marker, supports restore.
            backup = {rel: safe_path(project.root, rel).read_text(encoding='utf-8') if safe_path(project.root, rel).exists() else None for rel in targets}
            if changes:
                atomic_json(safe_path(project.root, '.agkit/install-backup.json'), {'files': backup, 'manifest': manifest, 'after': {rel: digest(data) for rel, data in targets.items()}})
            for rel, content in targets.items():
                path = safe_path(project.root, rel)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                manifest['files'][rel] = digest(content)
            atomic_json(manifest_path, manifest)
            project.event('install', {'profile': profile, 'changed': changes})
    return {'applied': apply, 'profile': profile, 'selected': chosen, 'changed': changes,
            'validation': validate_assets()}

def uninstall(project, apply=False, name=None):
    manifest_path = safe_path(project.root, '.agkit/install.json')
    with project_lock(project):
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'files': {}}
        removable, preserved = [], []
        for rel, expected in manifest['files'].items():
            if name and not rel.startswith('.agents/skills/' + name + '/'):
                continue
            path = safe_path(project.root, rel)
            if not path.exists():
                removable.append(rel)
            elif digest(path.read_bytes()) == expected:
                removable.append(rel)
            else:
                preserved.append(rel)
        if apply:
            for rel in removable:
                safe_path(project.root, rel).unlink(missing_ok=True)
                del manifest['files'][rel]
            atomic_json(manifest_path, manifest)
    return {'applied': apply, 'removed': removable, 'preserved_user_edits': preserved}

def doctor(project):
    tools = {name: shutil.which(name) for name in ['git', 'agy', 'antigravity', 'gemini', 'ollama', 'docker', 'node', 'npx']}
    return {'python': sys.version.split()[0], 'python_supported': sys.version_info >= (3, 11),
            'project': str(project.root), 'assets': validate_assets(), 'tools': tools,
            'antigravity_detected_on_path': bool(tools['agy'] or tools['antigravity']),
            'note': 'GUI-only installations may not appear on PATH. Live host compatibility is not inferred.'}


def rollback(project, apply=False):
    """Restore the previous installation snapshot only if current managed files match."""
    with project_lock(project):
        path = safe_path(project.root, '.agkit/install-backup.json')
        if not path.exists():
            raise ValueError('No installation snapshot available')
        snapshot = json.loads(path.read_text(encoding='utf-8'))
        for rel, expected in snapshot['after'].items():
            current = safe_path(project.root, rel)
            if not current.is_file() or digest(current.read_bytes()) != expected:
                raise ValueError('Rollback would overwrite changed or missing file: ' + rel)
        if apply:
            for rel, content in snapshot['files'].items():
                target = safe_path(project.root, rel)
                if content is None:
                    target.unlink(missing_ok=True)
                else:
                    target.write_bytes(content.encode('utf-8'))
            atomic_json(safe_path(project.root, '.agkit/install.json'), snapshot['manifest'])
            path.unlink()
    return {'applied': apply, 'files': list(snapshot['files'])}
