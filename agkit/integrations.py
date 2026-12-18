"""Optional local MCP profile validation without launching third-party processes."""
from pathlib import Path
import shutil

def validate(config):
    servers = config.get('mcpServers')
    if not isinstance(servers, dict) or not servers:
        raise ValueError('Expected a nonempty mcpServers map')
    result = []
    for name, server in servers.items():
        if not isinstance(server, dict):
            raise ValueError('Server definition must be an object')
        if bool(server.get('command')) == bool(server.get('serverUrl') or server.get('url')):
            raise ValueError('Choose exactly one stdio or HTTP transport')
        if server.get('command'):
            args = server.get('args', [])
            if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
                raise ValueError('MCP args must be a string list')
            found = shutil.which(server['command'])
        else:
            url = server.get('serverUrl') or server.get('url')
            if not isinstance(url, str) or not url.startswith('https://'):
                raise ValueError('Remote MCP requires HTTPS')
            found = None
        result.append({'name': name, 'disabled': server.get('disabled', False),
                       'executable_found': bool(found) if server.get('command') else None,
                       'live_connection_tested': False})
    return {'ok': True, 'profiles': result}
