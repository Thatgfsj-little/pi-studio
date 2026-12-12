"""Pi Studio · local, user-level configuration only."""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
import yaml

LEVELS = ('off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max')
TOOLS = ('read', 'grep', 'find', 'ls', 'bash', 'edit', 'write')
APIS = ('openai-completions', 'openai-responses', 'anthropic-messages', 'google-generative-ai')
EXPOSURES = ('codemode', 'deferred', 'direct', 'hidden')


def require(ok, msg='配置无效，请检查输入'):
    if not ok:
        raise ValueError(msg)


def endpoint(value):
    url = urlsplit(value)
    require(url.scheme in ('http', 'https') and url.hostname and not url.username, '请输入完整的 HTTP(S) 地址')
    return value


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
            state['providers'].append(dict(name=name, url=provider.get('baseUrl', ''), api=provider.get('api', ''), hasKey=bool(provider.get('apiKey'))))
            for m in provider.get('models', []):
                if m.get('type', 'llm') in ('classifier', 'image'):
                    continue
                state['models'].append(dict(provider=name, key=f"{name}/{m['id']}", id=m['id'], name=m.get('name') or m['id'],
                    context=m.get('contextWindow', 128000), tokens=m.get('maxTokens', 16384), reasoning=m.get('reasoning', False),
                    image='image' in m.get('input', []), mapping=m.get('thinkingLevelMap', {})))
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
                provider.update(api=d['api'], baseUrl=endpoint(d['url'].strip()))
                if d['key']:
                    credential = d['key'].strip()
                    require(not credential.startswith('!'), '请使用环境变量或密钥，不执行命令')
                    require(credential and not re.match(r'https?://', credential, re.I), '请填写密钥或 $环境变量，URL 请填入接口地址。')
                    provider['apiKey'] = credential
            store('models.json', self.catalog)
        elif kind == 'models':
            pid, mid = d['provider'], d['id'].strip()
            require(mid and not re.search(r'\s', mid) and pid in self.providers, '请填写有效模型 ID 和供应商')
            models = self.providers[pid].setdefault('models', [])
            m = next((m for m in models if m['id'] == mid), None)
            require((m is None) == new, '模型已存在或已被移除')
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
                context, tokens = int(d['context']), int(d['tokens'])
                require(0 < tokens <= context, '输出上限必须大于零，且不能超过上下文窗口')
                m.update(name=name or mid, contextWindow=context, maxTokens=tokens, reasoning=d['reasoning'],
                         input=['text', 'image'] if d['image'] else ['text'])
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
