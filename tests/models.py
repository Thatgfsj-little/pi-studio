"""Test model discovery and token-unit handling against loopback HTTP fixtures."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Store, _model_api_url, display_endpoint, discover_provider_models, format_token_count, parse_token_count

requests = []
redirect_hits = []


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        requests.append((parsed.path, query, dict(self.headers)))
        if parsed.path == '/redirect/models':
            self.send_response(302)
            self.send_header('Location', '/redirect-target')
            self.end_headers()
            return
        if parsed.path == '/redirect-target':
            redirect_hits.append(True)
        if parsed.path == '/openai/v1/models':
            assert self.headers.get('Authorization') == 'Bearer openai-secret'
            if query.get('after'):
                payload = {'data': [{'id': 'vendor/model:b', 'name': 'Second', 'context_length': 250000}],
                           'has_more': False}
            else:
                payload = {'data': [{'id': 'vendor/model:a', 'name': 'First', 'context_length': 128000,
                                     'top_provider': {'max_completion_tokens': 16000}},
                                    {'id': 'o3-mini', 'context_length': 200000,
                                     'top_provider': {'max_completion_tokens': 10000},
                                     'supported_parameters': ['reasoning']},
                                    {'id': 'bad model'}], 'has_more': True, 'last_id': 'cursor-1'}
        elif parsed.path == '/anthropic/v1/models':
            assert self.headers.get('x-api-key') == 'anthropic-secret'
            assert self.headers.get('anthropic-version') == '2023-06-01'
            payload = {'data': [{'id': 'claude-3-7-sonnet', 'display_name': 'Claude Sonnet',
                                 'context_window': 200000, 'max_tokens': 8192}],
                       'has_more': False}
        elif parsed.path == '/google/v1beta/models':
            assert self.headers.get('x-goog-api-key') == 'google-secret'
            assert query.get('pageSize') == ['100']
            payload = {'models': [{'name': 'models/gemini-2.5-flash', 'displayName': 'Gemini Flash',
                                   'inputTokenLimit': 1048576, 'outputTokenLimit': 65536,
                                   'supportedGenerationMethods': ['generateContent']}],
                       'nextPageToken': ''}
        elif parsed.path == '/env/v1/models':
            assert self.headers.get('Authorization') == 'Bearer auth-secret'
            assert self.headers.get('X-Workspace') == 'from-auth-env'
            payload = {'data': [{'id': 'from-env'}]}
        elif parsed.path == '/openrouter/v1/models/user':
            assert self.headers.get('Authorization') == 'Bearer router-secret'
            payload = {'data': [{'id': 'vendor/chat', 'name': 'Vendor Chat', 'context_length': 64000,
                                 'max_completion_tokens': 8000}]}
        else:
            self.send_error(404)
            return
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_):
        pass


def config(root, provider, api, url, key=None, **extra):
    item = {'api': api, 'baseUrl': url, **extra}
    if key is not None:
        item['apiKey'] = key
    (root / 'models.json').write_text(json.dumps({'providers': {provider: item}}))


server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
Thread(target=server.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{server.server_port}'
try:
    with TemporaryDirectory(prefix='pi-studio-models-') as directory:
        root = Path(directory)
        for value, expected in [('128K', 128000), ('1.5M', 1500000), ('16.384K', 16384), ('100', 100)]:
            assert parse_token_count(value) == expected
            assert parse_token_count(format_token_count(expected)) == expected
        for value in ('0', '1.5', '-1K', '1e3', 'NaN', '1.0001K', '999999999999999999999999999K'):
            try:
                parse_token_count(value)
            except ValueError:
                pass
            else:
                raise AssertionError(f'Accepted invalid token count: {value}')
        assert parse_token_count('1.000K') == 1000
        for url in ('https://u:p@example.test/v1', 'https://example.test/v1#fragment', 'https://example.test/\\path'):
            try:
                from config import endpoint
                endpoint(url)
            except ValueError:
                pass
            else:
                raise AssertionError(f'Accepted unsafe URL: {url}')

        config(root, 'custom-openai', 'openai-completions', f'{base}/openai/v1', 'openai-secret')
        found = discover_provider_models(root, 'custom-openai')
        assert [m['id'] for m in found] == ['vendor/model:a', 'o3-mini', 'vendor/model:b']
        assert found[1]['reasoning'] is True and found[0]['context'] == 128000
        assert requests[1][1].get('after') == ['cursor-1']

        config(root, 'anthropic-custom', 'anthropic-messages', f'{base}/anthropic', 'anthropic-secret')
        found = discover_provider_models(root, 'anthropic-custom')
        assert found[0]['reasoning'] and found[0]['image'] and found[0]['tokens'] == 8192
        assert requests[-1][1].get('limit') == ['100']

        config(root, 'google-custom', 'google-generative-ai', f'{base}/google', 'google-secret')
        found = discover_provider_models(root, 'google-custom')
        assert found[0]['id'] == 'gemini-2.5-flash' and found[0]['image'] and found[0]['reasoning']

        (root / 'auth.json').write_text(json.dumps({'env-custom': {
            'type': 'api_key', 'key': '$TOKEN', 'env': {'TOKEN': 'auth-secret', 'WORKSPACE': 'from-auth-env'}}}))
        config(root, 'env-custom', 'openai-completions', f'{base}/env/v1', headers={'X-Workspace': '$WORKSPACE'})
        assert discover_provider_models(root, 'env-custom')[0]['id'] == 'from-env'

        config(root, 'openrouter', 'openai-completions', f'{base}/openrouter/v1', 'router-secret')
        found = discover_provider_models(root, 'openrouter')
        assert found[0]['id'] == 'vendor/chat' and found[0]['tokens'] == 8000

        config(root, 'redirect', 'openai-completions', f'{base}/redirect', 'ignored')
        try:
            discover_provider_models(root, 'redirect')
        except ValueError as error:
            assert 'HTTP 302' in str(error)
        else:
            raise AssertionError('Redirect must be rejected')
        assert not redirect_hits
        try:
            _model_api_url('http://example.invalid/v1', 'openai-completions')
        except ValueError as error:
            assert 'HTTPS' in str(error)
        else:
            raise AssertionError('Remote HTTP endpoints must be rejected')

        safe = display_endpoint('https://gateway.example/v1?token=secret&tenant=private')
        assert 'secret' not in safe and 'private' not in safe
        (root / 'auth.json').unlink()
        config(root, 'persist', 'openai-completions', 'https://gateway.example/v1?token=secret&tenant=private')
        (root / 'agents').mkdir(); (root / 'skills').mkdir()
        store = Store(root); state = store.load()
        provider = state['providers'][0]
        store.save('providers', {'name': 'persist', 'url': provider['url'], 'api': 'openai-completions',
                                 'key': '', 'authHeader': True}, new=False)
        saved_url = json.loads((root / 'models.json').read_text())['providers']['persist']['baseUrl']
        assert 'token=secret' in saved_url and 'tenant=private' in saved_url

        store = Store(root); store.load()
        imported = [{'id': 'vendor/one', 'name': 'One', 'context': '1.5M', 'tokens': '16K',
                     'reasoning': True, 'image': True}]
        state = store.import_models('persist', imported)
        saved = json.loads((root / 'models.json').read_text())['providers']['persist']['models'][0]
        assert saved['contextWindow'] == 1500000 and saved['maxTokens'] == 16000
        assert saved['input'] == ['text', 'image'] and state['models'][0]['contextText'] == '1.5M'
        try:
            store.import_models('persist', imported)
        except ValueError as error:
            assert '已存在' in str(error)
        else:
            raise AssertionError('Duplicate model import must be rejected')
finally:
    server.shutdown()
    server.server_close()

print('Model discovery, auth isolation, API pagination, import and K/M parsing OK')
