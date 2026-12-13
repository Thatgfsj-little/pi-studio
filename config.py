"""Pi Studio · local, user-level configuration only."""
import ipaddress
import json
import os
import re
import tempfile
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import yaml

LEVELS = ('off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max')
TOOLS = ('read', 'grep', 'find', 'ls', 'bash', 'edit', 'write')
APIS = ('openai-completions', 'openai-responses', 'anthropic-messages', 'google-generative-ai')
EXPOSURES = ('codemode', 'deferred', 'direct', 'hidden')
MAX_CONTEXT = 9_007_199_254_740_991
MAX_MODEL_RESPONSE = 2 * 1024 * 1024
MAX_DISCOVERED_MODELS = 500
MAX_IMPORT_MODELS = 100
API_KEY_ENV = {
    'openai': 'OPENAI_API_KEY', 'openrouter': 'OPENROUTER_API_KEY',
    'anthropic': 'ANTHROPIC_API_KEY', 'google': 'GEMINI_API_KEY',
    'google-generative-ai': 'GEMINI_API_KEY', 'deepseek': 'DEEPSEEK_API_KEY',
    'groq': 'GROQ_API_KEY', 'together': 'TOGETHER_API_KEY', 'mistral': 'MISTRAL_API_KEY',
    'fireworks': 'FIREWORKS_API_KEY', 'xai': 'XAI_API_KEY', 'cerebras': 'CEREBRAS_API_KEY',
    'nvidia': 'NVIDIA_API_KEY', 'zai': 'ZAI_API_KEY', 'minimax': 'MINIMAX_API_KEY',
    'moonshot': 'MOONSHOT_API_KEY', 'moonshotai': 'MOONSHOT_API_KEY', 'baseten': 'BASETEN_API_KEY',
    'vercel-ai-gateway': 'AI_GATEWAY_API_KEY', 'opencode': 'OPENCODE_API_KEY',
}


def require(ok, msg='配置无效，请检查输入'):
    if not ok:
        raise ValueError(msg)


def endpoint(value):
    require(isinstance(value, str) and len(value) <= 8192, 'HTTP(S) 地址无效或超过 8192 个字符。')
    try:
        url = urlsplit(value)
        host = url.hostname
        url.port
    except ValueError:
        raise ValueError('请输入完整的 HTTP(S) 地址') from None
    require(url.scheme in ('http', 'https') and host and url.username is None and url.password is None
            and '#' not in value, '请输入完整且不含凭据或 fragment 的 HTTP(S) 地址。')
    require(not re.search(r'[\r\n\x00-\x20\\]', value), 'HTTP(S) 地址包含无效字符。')
    return value


def display_endpoint(value):
    try:
        parts = urlsplit(value)
        query = parse_qsl(parts.query, keep_blank_values=True)
        host, port = parts.hostname, parts.port
    except (TypeError, ValueError):
        return ''
    if not host or parts.username is not None or parts.password is not None:
        return ''
    netloc = f'[{host}]' if ':' in host else host
    if port:
        netloc += f':{port}'
    if query:
        query = [(name, '••••') for name, _ in query]
    return urlunsplit(parts._replace(netloc=netloc, query=urlencode(query), fragment=''))


def valid_model_id(value):
    return isinstance(value, str) and 0 < len(value) <= 300 and not re.search(r'[\s\x00-\x1f\x7f]', value)


def parse_token_count(value):
    text = str(value).strip()
    require(len(text) <= 40, 'token 数格式无效。')
    match = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)\s*([kKmM]?)', text)
    require(match, '请输入正整数 token 数，或使用 128K、1.5M 格式。')
    try:
        with localcontext() as context:
            context.prec = 60
            amount = Decimal(match.group(1))
            result = amount * {'': 1, 'k': 1_000, 'm': 1_000_000}[match.group(2).lower()]
    except InvalidOperation:
        raise ValueError('token 数格式无效。') from None
    require(result == result.to_integral_value(), '换算后的 token 数必须是整数。')
    count = int(result)
    require(0 < count <= MAX_CONTEXT, 'token 数必须大于零且不能超过安全整数上限。')
    return count


def format_token_count(value):
    count = parse_token_count(value)
    for suffix, scale in (('M', 1_000_000), ('K', 1_000)):
        amount = Decimal(count) / scale
        if count >= scale and -amount.normalize().as_tuple().exponent <= 2:
            return f'{format(amount.normalize(), "f")}{suffix}'
    return str(count)



class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, '重定向已阻止。请检查模型服务 API 地址。', headers, fp)


def _token_metadata(item, *fields):
    for field in fields:
        number = item.get(field)
        if isinstance(number, int) and not isinstance(number, bool) and 0 < number <= MAX_CONTEXT:
            return number
    return None


def provider_has_api_key(root, provider_id, provider):
    try:
        key, _, _ = _provider_key(root, provider_id, provider)
        return bool(key)
    except ValueError:
        return False


def _provider_key(root, provider_id, provider):
    auth_path = Path(root) / 'auth.json'
    require(not auth_path.is_symlink(), '拒绝通过 auth.json 符号链接访问外部认证信息。')
    if auth_path.is_file():
        try:
            auth = json.loads(auth_path.read_text())
        except (OSError, ValueError):
            raise ValueError('Pi 的 auth.json 格式无效。') from None
        saved = auth.get(provider_id) if isinstance(auth, dict) else None
        if isinstance(saved, dict) and saved.get('type') == 'oauth':
            raise ValueError('该供应商使用 OAuth 认证；请为模型服务配置专用 API 密钥。')
        if isinstance(saved, dict) and saved.get('type') == 'api_key':
            key = saved.get('key')
            if key:
                if not isinstance(key, str) or key.startswith('!'):
                    raise ValueError('获取模型时不会执行 auth.json 中的密钥命令。')
                default_auth = provider_id in ('openai', 'openrouter') or str(provider.get('api', '')).startswith('openai-')
                credential_env = saved.get('env') if isinstance(saved.get('env'), dict) else {}
                auth_header = saved.get('authHeader', provider.get('authHeader', default_auth))
                require(type(auth_header) is bool, 'auth.json 中的认证方式配置无效。')
                return _expand_key(key, credential_env), auth_header, credential_env
    key = provider.get('apiKey')
    if key:
        if not isinstance(key, str) or key.startswith('!'):
            raise ValueError('模型查询不会执行 models.json 中的密钥命令。')
        default_auth = provider_id in ('openai', 'openrouter') or str(provider.get('api', '')).startswith('openai-')
        auth_header = provider.get('authHeader', default_auth)
        require(type(auth_header) is bool, '供应商认证方式配置无效。')
        return _expand_key(key), auth_header, {}
    variable = API_KEY_ENV.get(provider_id)
    default_auth = provider_id in ('openai', 'openrouter') or str(provider.get('api', '')).startswith('openai-')
    key = os.environ.get(variable) if variable else None
    auth_header = provider.get('authHeader', default_auth)
    require(type(auth_header) is bool, '供应商认证方式配置无效。')
    return (_validate_credential(key), auth_header, {}) if key else (None, auth_header, {})


def _validate_credential(value):
    require(isinstance(value, str) and bool(value) and not re.search(r'[\x00-\x1f\x7f]', value),
            'API 密钥不存在或包含无效控制字符。')
    return value


def _expand_key(key, credential_env=None):
    if key.startswith(('$$', '$!')):
        value = key[1:]
    elif key.startswith('$'):
        name = key[1:]
        if name.startswith('{') and name.endswith('}'):
            name = name[1:-1]
        require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name), 'API 密钥环境变量名无效。')
        value = credential_env[name] if isinstance(credential_env, dict) and name in credential_env else os.environ.get(name, '')
    else:
        value = key
    return _validate_credential(value)


def _model_api_headers(provider, api, key, auth_header=False, credential_env=None):
    headers = {'Accept': 'application/json'}
    configured = provider.get('headers', {})
    require(isinstance(configured, dict), '供应商 HTTP headers 必须是对象。')
    for name, value in configured.items():
        require(isinstance(name, str) and re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name),
                '供应商 HTTP header 名称无效。')
        require(isinstance(value, str) and not value.startswith('!'), '模型查询不会执行 HTTP header 命令。')
        if value.startswith(('$$', '$!')):
            value = value[1:]
        elif value.startswith('$'):
            variable = value[1:]
            if variable.startswith('{') and variable.endswith('}'):
                variable = variable[1:-1]
            require(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', variable), 'HTTP header 环境变量名无效。')
            value = credential_env[variable] if isinstance(credential_env, dict) and variable in credential_env else os.environ.get(variable, '')
        require(isinstance(value, str) and bool(value) and not re.search(r'[\x00-\x1f\x7f]', value),
                'HTTP header 不存在或包含无效控制字符。')
        headers[name] = value
    if api == 'anthropic-messages':
        headers.setdefault('anthropic-version', '2023-06-01')
    if key:
        if auth_header:
            headers['Authorization'] = f'Bearer {key}'
        elif api == 'anthropic-messages':
            headers.setdefault('x-api-key', key)
        elif api == 'google-generative-ai':
            headers.setdefault('x-goog-api-key', key)
        else:
            headers['x-api-key'] = key
    return headers


def _model_api_url(base_url, api, provider_id=None):
    parts = urlsplit(endpoint(base_url.strip()))
    if parts.scheme == 'http':
        host = (parts.hostname or '').lower().rstrip('.')
        try:
            local = ipaddress.ip_address(host).is_loopback
        except ValueError:
            local = host == 'localhost'
        require(local, '为保护 API 密钥，非加密 HTTP 仅支持本机回环地址；远程服务请使用 HTTPS。')
    path = parts.path.rstrip('/')
    if provider_id == 'openrouter':
        require(not path.endswith('/models/user'), 'OpenRouter baseUrl 应为 API 根目录，而不是 /models/user 端点。')
        path += '/models/user'
        return parts._replace(path=path).geturl()
    if api == 'anthropic-messages':
        if not path.endswith('/v1'):
            path += '/v1'
        path += '/models'
        param = 'limit'
    elif api == 'google-generative-ai':
        if not path.endswith(('/v1', '/v1beta')):
            path += '/v1beta'
        path += '/models'
        param = 'pageSize'
    else:
        path += '/models'
        param = 'limit'
    query = parse_qsl(parts.query, keep_blank_values=True)
    require(len(query) <= 100, '供应商地址查询参数数量超出限制。')
    if api in ('anthropic-messages', 'google-generative-ai') and not any(k == param for k, _ in query):
        query.append((param, '100'))
    return parts._replace(path=path, query=urlencode(query)).geturl()


def _normalize_provider_model(item, api):
    if api == 'google-generative-ai':
        model_id = item.get('name')
        name = item.get('displayName') or model_id
        context = _token_metadata(item, 'inputTokenLimit')
        output = _token_metadata(item, 'outputTokenLimit')
        supported = item.get('supportedGenerationMethods')
        if isinstance(supported, list) and 'generateContent' not in supported:
            return None
        modalities = item.get('supportedInput')
        image = isinstance(modalities, dict) and 'IMAGE' in modalities.get('modalities', [])
    else:
        model_id = item.get('id')
        name = item.get('display_name') or item.get('name') or model_id
        if api == 'anthropic-messages':
            context = _token_metadata(item, 'context_window', 'max_input_tokens')
            output = _token_metadata(item, 'max_tokens')
            image = False
        else:
            context = _token_metadata(item, 'context_length', 'context_window', 'max_input_tokens')
            top = item.get('top_provider')
            output = _token_metadata(item, 'max_completion_tokens')
            if output is None and isinstance(top, dict):
                output = _token_metadata(top, 'max_completion_tokens')
            architecture = item.get('architecture')
            modalities = architecture.get('input_modalities', []) if isinstance(architecture, dict) else []
            image = isinstance(modalities, list) and 'image' in [str(x).lower() for x in modalities]
    if not isinstance(model_id, str):
        return None
    model_id = model_id.removeprefix('models/').strip()
    if not valid_model_id(model_id):
        return None
    if not isinstance(name, str):
        name = model_id
    name = ''.join(c for c in name if ord(c) >= 32 and ord(c) != 127).strip()[:200] or model_id
    context = context or 128_000
    tokens = min(output or 16_384, context)
    reasoning = False
    if api == 'google-generative-ai':
        reasoning = any(part in model_id.lower() for part in ('thinking', 'gemini-2.5', 'gemini-3'))
        image = image or 'gemini' in model_id.lower()
    elif api == 'anthropic-messages':
        reasoning = any(part in model_id.lower() for part in ('claude-3-7', 'claude-3.7', 'claude-4'))
        image = any(part in model_id.lower() for part in ('claude-3', 'claude-4'))
    elif api == 'openai-completions':
        params = item.get('supported_parameters', [])
        reasoning = (isinstance(params, list) and 'reasoning' in params) or bool(
            re.search(r'(?<![a-z0-9])o(?:1|3|4)(?![0-9])', model_id.lower()))
    return dict(id=model_id, name=name, context=context, tokens=tokens, reasoning=reasoning, image=image)


def discover_provider_models(root, provider_id, cancel_event=None):
    require(isinstance(provider_id, str) and re.fullmatch(r'[A-Za-z0-9._-]{1,128}', provider_id), '供应商 ID 无效。')
    try:
        root = Path(root).absolute()
        require(root.resolve() == root, '拒绝通过符号链接访问 Pi 配置目录。')
        config = root / 'models.json'
        require(not config.is_symlink() and config.resolve() == config,
                '拒绝通过符号链接读取供应商配置。')
        models_file = json.loads(config.read_text()) if config.is_file() else {}
    except (OSError, ValueError):
        raise ValueError('models.json 格式无效或不可读取。') from None
    providers = models_file.get('providers', {}) if isinstance(models_file, dict) else {}
    provider = providers.get(provider_id) if isinstance(providers, dict) else None
    if not isinstance(provider, dict):
        raise ValueError('供应商不存在或配置格式无效，请刷新后重试。')
    api = provider.get('api')
    if api not in APIS:
        raise ValueError('此供应商协议不支持自动获取模型，请手动添加。')
    base = provider.get('baseUrl')
    if not isinstance(base, str) or not base.strip():
        raise ValueError('请先填写供应商 API 地址。')
    key, auth_header, credential_env = _provider_key(root, provider_id, provider)
    headers = _model_api_headers(provider, api, key, auth_header, credential_env)
    url = _model_api_url(base, api, provider_id)
    opener = build_opener(_NoRedirect)
    output, seen = [], set()
    cursor = None
    for _ in range(5):
        require(cancel_event is None or not cancel_event.is_set(), '模型获取已取消。')
        parts = urlsplit(url)
        query = parse_qsl(parts.query, keep_blank_values=True)
        require(len(query) <= 100, '供应商地址查询参数数量超出限制。')
        if cursor:
            cursor_key = 'pageToken' if api == 'google-generative-ai' else 'after_id' if api == 'anthropic-messages' else 'after'
            query = [(key, value) for key, value in query if key != cursor_key]
            query.append((cursor_key, cursor))
        request_url = parts._replace(query=urlencode(query)).geturl()
        request = Request(request_url, headers=headers, method='GET')
        try:
            with opener.open(request, timeout=10) as response:
                raw = response.read(MAX_MODEL_RESPONSE + 1)
                if len(raw) > MAX_MODEL_RESPONSE:
                    raise ValueError('模型服务响应超过 2 MB 限制。')
        except HTTPError as exc:
            raise ValueError(f'模型服务返回 HTTP {exc.code}。请检查供应商 API 地址与认证。') from None
        except (URLError, TimeoutError, OSError):
            raise ValueError('无法连接模型服务；请检查 API 地址、网络、TLS 证书与认证。') from None
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise ValueError('模型服务未返回有效的 JSON 模型列表。') from None
        if not isinstance(payload, dict):
            raise ValueError('模型服务返回的 JSON 格式无效。')
        records = payload.get('models' if api == 'google-generative-ai' else 'data')
        if not isinstance(records, list):
            raise ValueError('模型服务返回的模型列表无效。')
        for item in records:
            if not isinstance(item, dict):
                continue
            model = _normalize_provider_model(item, api)
            if model and model['id'] not in seen:
                seen.add(model['id'])
                output.append(model)
                if len(output) >= MAX_DISCOVERED_MODELS:
                    return output
        if api == 'google-generative-ai':
            cursor = payload.get('nextPageToken')
        else:
            cursor = payload.get('last_id') if payload.get('has_more') is True else None
        if not isinstance(cursor, str) or not cursor or len(cursor) > 500:
            break
    require(output, '该供应商没有返回可用的文本对话模型。')
    return output


# Pi uses YAML 1.2; PyYAML would otherwise interpret the thinking level 'off' as False.
class Frontmatter(yaml.SafeLoader):
    yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in rules if not tag.endswith((':bool', ':timestamp'))]
                               for k, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()}


Frontmatter.add_implicit_resolver('tag:yaml.org,2002:bool', re.compile('^(?:true|false)$', re.I), list('tTfF'))


def decode(text):
    match = re.match(r'\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)', text.replace('\r\n', '\n'), re.S)
    require(match, '缺少 YAML 文件头')
    meta = yaml.load(match[1], Loader=Frontmatter)
    require(isinstance(meta, dict) and isinstance(meta.get('name'), str), '文件头缺少名称')
    return meta, match.string[match.end():].strip()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data.encode())
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


class Store:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self.before = {}

    def path(self, rel):
        p = self.root / rel
        require(p.is_relative_to(self.root) and '..' not in p.parts and p.resolve() == p,
                f'不读写软链接或外部文件：{rel}')
        return p

    def read(self, rel):
        p = self.path(rel)
        data = p.read_bytes() if p.exists() else None
        self.before[rel] = data
        return data.decode() if data is not None else ''

    def load(self):
        self.before.clear()
        def config(file):
            raw = self.read(file)
            if self.before[file] is None:
                return {}
            try:
                obj = json.loads(raw)
            except ValueError as exc:
                raise ValueError(f'{file} 格式错误：{exc}') from None
            require(isinstance(obj, dict), f'{file} 顶层必须为对象')
            return obj
        self.settings = config('settings.json')
        self.catalog = config('models.json')
        self.mcp = config('mcp.json')
        self.providers = self.catalog.setdefault('providers', {})
        self.servers = self.mcp.setdefault('mcpServers', {})
        s = self.settings
        key = f"{s.get('defaultProvider', '')}/{s.get('defaultModel', '')}".strip('/')
        state = dict(default=key, thinking=s.get('modelThinkingLevels', {}).get(key, s.get('defaultThinkingLevel', 'medium')),
                     levels=LEVELS, tools=TOOLS, apis=APIS, exposures=EXPOSURES, agents=[], skills=[], models=[], providers=[],
                     servers=[], memory=self.read('AGENTS.md'), warnings=[], path=str(self.root))
        for name, provider in self.providers.items():
            default_auth = name in ('openai', 'openrouter') or str(provider.get('api', '')).startswith('openai-')
            state['providers'].append(dict(name=name, url=display_endpoint(provider.get('baseUrl', '')),
                                           api=provider.get('api', ''),
                                           hasKey=bool(provider.get('apiKey')) or provider_has_api_key(self.root, name, provider),
                                           authHeader=bool(provider.get('authHeader', default_auth))))
            for m in provider.get('models', []):
                if not isinstance(m, dict) or not isinstance(m.get('id'), str):
                    continue
                if m.get('type', 'llm') in ('classifier', 'image'):
                    continue
                context = m.get('contextWindow', 128000)
                tokens = m.get('maxTokens', 16384)
                try:
                    context_text, tokens_text = format_token_count(context), format_token_count(tokens)
                except (TypeError, ValueError):
                    context, tokens = 128000, 16384
                    context_text, tokens_text = '128K', '16K'
                state['models'].append(dict(provider=name, key=f"{name}/{m['id']}", id=m['id'], name=m.get('name') or m['id'],
                    context=context, tokens=tokens, contextText=context_text, tokensText=tokens_text,
                    reasoning=m.get('reasoning', False), image='image' in m.get('input', []), mapping=m.get('thinkingLevelMap', {})))
        for name, server in self.servers.items():
            state['servers'].append(dict(name=name, http='url' in server, address=server.get('url') or server.get('command', ''),
                args=json.dumps(server.get('args', []), ensure_ascii=False), enabled=server.get('enabled', True),
                description=server.get('description', ''), exposure=server.get('exposure', 'codemode'), timeout=server.get('timeout', 60)))
        self.docs = {}
        for kind in ('agents', 'skills'):
            directory = self.path(kind)
            paths = list(directory.glob('*.md'))
            if kind == 'skills':
                paths += list(directory.rglob('SKILL.md'))
            for p in sorted(set(paths)):
                rel = str(p.relative_to(self.root))
                try:
                    meta, body = decode(self.read(rel))
                    name = meta['name']
                    require((kind, name) not in self.docs, '名称重复')
                    tools = meta.get('tools', ['read', 'bash', 'edit', 'write'])
                    if isinstance(tools, str):
                        tools = [t.strip() for t in tools.split(',') if t.strip()]
                    if kind == 'agents':
                        require(isinstance(tools, list) and all(t in TOOLS for t in tools), '工具列表不兼容')
                        require(isinstance(meta.get('alternatives', []), list) and meta.get('thinking', '') in ('', *LEVELS))
                    self.docs[kind, name] = (rel, meta)
                    state[kind].append(dict(name=name, description=meta.get('description', ''), body=body, tools=tools,
                        model=meta.get('model', ''), alternatives=meta.get('alternatives', []),
                        thinking=meta.get('thinking', ''), enabled=meta.get('enabled', True),
                        manual=meta.get('disable-model-invocation', False)))
                except (ValueError, OSError, yaml.YAMLError):
                    state['warnings'].append(f'{rel} 无法解析或名称重复，已跳过')
        return state

    def save(self, kind, d, new=False, delete=False):
        name = d.get('name', '').strip()
        require(not (new and delete))
        if new and kind != 'models':
            require(re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', name), '名称限 1–64 个字母、数字、下划线或连字符')
        def unchanged(rel):
            p = self.path(rel)
            require((p.read_bytes() if p.exists() else None) == self.before.get(rel), f'{rel} 已在外部修改，请刷新后重试')
        if kind in ('agents', 'default'):
            unchanged('models.json')
        def commit(rel, text):
            unchanged(rel)
            p = self.path(rel)
            old = self.before.get(rel)
            if old is not None:
                backup = self.path('studio-backup/' + rel + '.bak')
                atomic(backup, old.decode())
            if text is None:
                require(old is not None)
                p.unlink()
            else:
                atomic(p, text)
        def store(rel, obj):
            commit(rel, json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
        if kind == 'memory':
            require(not delete and d['body'].strip(), '全局记忆不能为空')
            commit('AGENTS.md', d['body'].rstrip() + '\n')
        elif kind == 'default':
            provider, sep, model = d['model'].partition('/')
            require(provider and sep and model and d['thinking'] in LEVELS, '请选择模型和思考等级')
            s = self.settings
            s.update(defaultProvider=provider, defaultModel=model, defaultThinkingLevel=d['thinking'])
            if d['model'] in s.get('modelThinkingLevels', {}):
                s['modelThinkingLevels'][d['model']] = d['thinking']
            store('settings.json', s)
        elif kind == 'providers':
            require((name in self.providers) != new, '供应商已存在或已被移除')
            provider = self.providers.setdefault(name, {})
            if delete:
                require(not provider.get('models'), '请先移除该供应商的模型')
                del self.providers[name]
            else:
                require(d['api'] in APIS or d['api'] == provider.get('api'))
                entered_url = d['url'].strip()
                saved_url = provider.get('baseUrl', '')
                if entered_url != display_endpoint(saved_url):
                    try:
                        old_parts, new_parts = urlsplit(saved_url), urlsplit(entered_url)
                        old_values = {}
                        for key, value in parse_qsl(old_parts.query, keep_blank_values=True):
                            old_values.setdefault(key, []).append(value)
                        same_endpoint = (old_parts.scheme.lower(), old_parts.hostname, old_parts.port, old_parts.path) == (
                            new_parts.scheme.lower(), new_parts.hostname, new_parts.port, new_parts.path)
                        query = []
                        for key, value in parse_qsl(new_parts.query, keep_blank_values=True):
                            if value == '••••':
                                if not same_endpoint:
                                    raise ValueError('接口地址已更改；为避免将旧查询密钥发给新服务器，请重新填写 URL。')
                                require(bool(old_values.get(key)), '掩码参数无法识别，请重新填写 URL。')
                                value = old_values[key].pop(0)
                            query.append((key, value))
                        entered_url = urlunsplit(new_parts._replace(query=urlencode(query)))
                    except (TypeError, ValueError):
                        raise ValueError('接口地址格式无效。') from None
                    saved_url = endpoint(entered_url)
                default_auth = name in ('openai', 'openrouter') or str(d['api']).startswith('openai-')
                auth_header = d.get('authHeader', provider.get('authHeader', default_auth))
                require(type(auth_header) is bool, 'Authorization 认证选项无效。')
                provider.update(api=d['api'], baseUrl=saved_url, authHeader=auth_header)
                if d['key']:
                    credential = d['key'].strip()
                    require(not credential.startswith('!'), '请使用环境变量或密钥，不执行命令')
                    require(credential and not re.match(r'https?://', credential, re.I), '请填写密钥或 $环境变量，URL 请填入接口地址。')
                    provider['apiKey'] = credential
            store('models.json', self.catalog)
        elif kind == 'models':
            pid, mid = d['provider'], str(d['id']).strip()
            require(isinstance(pid, str) and re.fullmatch(r'[A-Za-z0-9._-]{1,128}', pid)
                    and valid_model_id(mid) and pid in self.providers, '请填写有效模型 ID 和供应商。')
            models = self.providers[pid].setdefault('models', [])
            m = next((m for m in models if m['id'] == mid), None)
            require((m is None) == new, '模型已存在或已被移除')
            original = dict(m) if m is not None else None
            if delete:
                key = f'{pid}/{mid}'
                unchanged('settings.json')
                for path in self.path('agents').glob('*.md'):
                    unchanged(str(path.relative_to(self.root)))
                require((pid, mid) != (self.settings.get('defaultProvider'), self.settings.get('defaultModel')) and
                        not any(meta.get('model') == key or key in meta.get('alternatives', [])
                                for (k, _), (_, meta) in self.docs.items() if k == 'agents'), '默认模型或子代理仍在使用它')
                models.remove(m)
            else:
                if new:
                    m = {'id': mid}
                    models.append(m)
                context, tokens = parse_token_count(d['context']), parse_token_count(d['tokens'])
                require(tokens <= context, '输出上限不能超过上下文窗口。')
                display_name = str(name or mid).strip()
                require(bool(display_name) and len(display_name) <= 200
                        and not re.search(r'[\r\n\x00-\x1f\x7f]', display_name),
                        '模型显示名称不能为空、不能超过 200 个字符，也不能包含控制字符。')
                require(type(d['reasoning']) is bool and type(d['image']) is bool, '模型能力必须使用布尔值。')
                m.update(name=display_name, contextWindow=context, maxTokens=tokens, reasoning=d['reasoning'],
                         input=['text', 'image'] if d['image'] else ['text'])
                if not new:
                    for key, value in original.items():
                        if key not in ('id', 'name', 'contextWindow', 'maxTokens', 'reasoning', 'input'):
                            m.setdefault(key, value)
            store('models.json', self.catalog)
        elif kind == 'servers':
            require((name in self.servers) != new, '服务器已存在或已被移除')
            server = self.servers.setdefault(name, {})
            if delete:
                del self.servers[name]
            else:
                address = d['address'].strip()
                require(address and d['exposure'] in (*EXPOSURES, 'codemode-deferred') and int(d['timeout']) > 0)
                require(new or ('url' in server) == d['http'], '更改连接类型请新建服务器')
                if d['http']:
                    server.update(url=endpoint(address))
                else:
                    args = json.loads(d['args'] or '[]')
                    require(isinstance(args, list) and all(isinstance(a, str) for a in args), '参数必须是 JSON 字符串数组')
                    server.update(command=address, args=args)
                server.update(description=d['description'], exposure=d['exposure'], timeout=int(d['timeout']), enabled=d['enabled'])
            store('mcp.json', self.mcp)
        elif kind in ('agents', 'skills'):
            is_agent = kind == 'agents'
            require(((kind, name) in self.docs) != new, '名称已存在或已被移除')
            if new and not is_agent:
                require(re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*', name), '技能名请用小写字母、数字和单连字符')
            rel, meta = self.docs.get((kind, name), (f'agents/{name}.md' if is_agent else f'skills/{name}/SKILL.md', {}))
            if new:
                require(not self.path(rel).exists(), '同名文件已存在')
            if delete:
                commit(rel, None)
            else:
                desc = d['description'].strip()
                require(desc and len(desc) <= 1024 and d['body'].strip(), '描述和正文不能为空，描述最多 1024 字符')
                meta.update(name=name, description=desc)
                if is_agent:
                    require(all(t in TOOLS for t in d['tools']) and d['thinking'] in ('', *LEVELS))
                    require(not d['model'] or '/' in d['model'], '请选择有效模型')
                    alternatives = d.get('alternatives', [])
                    require(isinstance(alternatives, list) and all(isinstance(k, str) and '/' in k for k in alternatives))
                    meta.update(tools=d['tools'], enabled=d['enabled'], alternatives=[k for k in alternatives if k != d['model']])
                    for field in ('model', 'thinking'):
                        if d[field]:
                            meta[field] = d[field]
                        else:
                            meta.pop(field, None)
                else:
                    meta['disable-model-invocation'] = d['manual']
                header = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=2000)
                commit(rel, f"---\n{header}---\n\n{d['body'].strip()}\n")
        else:
            raise ValueError('未知配置项')

    @staticmethod
    def discover(root, provider_id, cancel_event=None):
        return discover_provider_models(root, provider_id, cancel_event)

    def import_models(self, provider_id, imported):
        require(isinstance(provider_id, str) and provider_id in self.providers,
                '供应商不存在，请刷新后重试。')
        require(isinstance(imported, list) and 1 <= len(imported) <= MAX_IMPORT_MODELS,
                f'请选择 1 到 {MAX_IMPORT_MODELS} 个模型导入。')
        require(sum(len(json.dumps(item, ensure_ascii=False)) for item in imported if isinstance(item, dict)) <= MAX_MODEL_RESPONSE,
                '导入数据超过 2 MB 限制。')
        rel = 'models.json'
        old = self.before.get(rel)
        require(self.providers[provider_id].get('api') in APIS, '该供应商已不支持模型导入，请刷新后重试。')
        current = self.providers[provider_id].setdefault('models', [])
        require(isinstance(current, list) and all(isinstance(model, dict) for model in current),
                'models.json 中的模型列表格式无效。')
        existing = {model.get('id') for model in current}
        batch_ids, candidates = set(), []
        for item in imported:
            require(isinstance(item, dict), '模型导入数据格式无效。')
            model_id = item.get('id')
            require(valid_model_id(model_id), '模型 ID 不能为空、不能超过 300 个字符，也不能包含空格或控制字符。')
            require(model_id not in existing and model_id not in batch_ids, f'模型已存在或重复：{model_id}')
            batch_ids.add(model_id)
            display_name = item.get('name', model_id)
            require(isinstance(display_name, str) and bool(display_name.strip()) and len(display_name.strip()) <= 200
                    and not re.search(r'[\r\n\x00-\x1f\x7f]', display_name), '模型显示名称格式无效。')
            context = parse_token_count(item.get('context'))
            max_tokens = parse_token_count(item.get('tokens'))
            require(max_tokens <= context, f'{model_id}：输出上限不能超过上下文窗口。')
            reasoning, image = item.get('reasoning', False), item.get('image', False)
            require(type(reasoning) is bool and type(image) is bool, '模型能力必须使用布尔值。')
            candidates.append(dict(id=model_id, name=display_name.strip(), contextWindow=context,
                                  maxTokens=max_tokens, reasoning=reasoning,
                                  input=['text', 'image'] if image else ['text']))
        path = self.path(rel)
        require((path.read_bytes() if path.exists() else None) == old,
                'models.json 已被外部修改，请刷新后重新获取模型。')
        self.providers[provider_id]['models'].extend(candidates)
        content = json.dumps(self.catalog, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
        if old is not None:
            atomic(self.path('studio-backup/models.json.bak'), old.decode())
        atomic(path, content)
        self.before[rel] = content.encode()
        return self.load()
