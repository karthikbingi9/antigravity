"""Optional explicit provider calls; no background model requests or quota bypass."""
import json
import subprocess
import urllib.request
from .core import redact

def route(config, complexity='simple', context_chars=0):
    models = config.get('models', [])
    eligible = [m for m in models if m.get('enabled') is True and m.get('max_context_chars', 0) >= context_chars
                and complexity in m.get('tasks', []) and m.get('remaining_requests', 1) > 0]
    eligible.sort(key=lambda m: (m.get('priority', 100), m.get('cost_rank', 100)))
    if not eligible:
        return {'status': 'blocked', 'reason': 'No enabled model meets configured constraints'}
    return {'status': 'selected', 'model': eligible[0], 'fallbacks': eligible[1:],
            'note': 'Quotas, context limits and ranking are user-supplied; not live provider telemetry.'}

def generate(model, prompt, apply=False):
    if len(prompt) > model.get('max_context_chars', 0):
        raise ValueError('Prompt exceeds configured character limit')
    provider = model.get('provider')
    if provider not in {'gemini-cli', 'ollama'} or not model.get('name'):
        raise ValueError('Supported providers: gemini-cli, ollama; explicit model name required')
    if not apply:
        return {'provider': provider, 'model': model['name'], 'executed': False}
    if provider == 'gemini-cli':
        # User's Gemini CLI permission policy remains active. No auto-approve flags.
        result = subprocess.run(['gemini', '-m', model['name'], '-p', prompt, '--output-format', 'json'],
                                capture_output=True, text=True, timeout=180, check=False)
        if result.returncode:
            return {'status': 'failed', 'error': redact(result.stderr[:4000]), 'exit_code': result.returncode}
        return {'status': 'completed', 'result': json.loads(result.stdout)}
    # Loopback-only endpoint: never silently send project data to a remote host.
    request = urllib.request.Request('http://127.0.0.1:11434/api/generate',
        data=json.dumps({'model': model['name'], 'prompt': prompt, 'stream': False}).encode(),
        headers={'Content-Type': 'application/json'}, method='POST')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=180) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError('Provider response exceeds limit')
        return {'status': 'completed', 'result': json.loads(raw)}
