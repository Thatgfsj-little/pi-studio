import json
import os
import re
import sys
from copy import deepcopy
from threading import Event, Thread
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('WebKit2', '4.1')
from gi.repository import Gio, GLib, Gtk, WebKit2
from config import Store

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('PI_CODING_AGENT_DIR') or Path.home()/'.pi/agent').expanduser()


def javascript_json(value):
    return json.dumps(value, ensure_ascii=False).replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')


def groups(app):
    return [w for w in app.get_windows() if hasattr(w, 'panes') and not w.closed]


def group_info(app):
    return [dict(id=w.get_id(), title=w.title_text, folder=w.folder, live=len(w.live), total=len(w.panes))
            for w in groups(app)]


def changed(app):
    for w in app.get_windows():
        if isinstance(w, Window):
            w.view.evaluate_javascript('window.gridChanged?.(' + javascript_json(group_info(app)) + ')', -1)


def launch(app, root, layout, directory, mode='pi', model=''):
    if not isinstance(layout, str) or not re.fullmatch('[1-4]x[1-4]', layout) or mode not in ('pi', 'shell'):
        raise ValueError('布局应为 1×1 到 4×4，请检查启动方式。')
    folder = Path(directory).expanduser()
    if not folder.is_absolute() or not folder.is_dir() or not os.access(folder, os.X_OK):
        raise ValueError('工作目录不可用，请填写存在的绝对路径或 ~/ 开头的路径。')
    try:
        from workspace import Workspace
    except (ValueError, ImportError) as exc:
        raise ValueError('无法加载终端组件，请安装 gir1.2-vte-2.91。') from exc
    workspace = Workspace(app, int(layout[0]), int(layout[2]), str(folder), mode, model, root,
                          lambda: activate(app, 'grid', folder, root), lambda: changed(app))
    workspace.present()
    return workspace


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, root=ROOT, page='home', directory=None):
        super().__init__(application=app, title='Pi Studio')
        self.set_default_size(1160, 800)
        self.set_size_request(840, 610)
        self.set_icon_from_file(str(HERE/'studio.svg'))
        self.store = Store(root)
        self.directory = str(directory or Path.cwd())
        self.start_page = page
        self.model_keys = set()
        self.discovery_id = 0
        self.discovery_cancel = None
        self.connect('destroy', self.cancel_discovery)
        manager = WebKit2.UserContentManager()
        manager.connect('script-message-received::studio', self.request)
        manager.register_script_message_handler('studio')
        self.view = WebKit2.WebView(user_content_manager=manager, is_ephemeral=True)
        self.view.get_settings().set_enable_write_console_messages_to_stdout('--debug' in sys.argv)
        self.view.connect('context-menu', lambda *_: True)
        self.view.connect('decide-policy', self.policy)
        self.add(self.view)
        css = (HERE/'style.css').read_text()
        js = (HERE/'ui.js').read_text() + '\n' + (HERE/'grid.js').read_text()
        self.view.load_html(f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>{css}</style><body><aside></aside><main>正在读取本机配置…</main><dialog></dialog><div id="toast" role="status"></div>
<script>{js}</script></body></html>''', 'about:blank')

    @staticmethod
    def policy(_, decision, kind):
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            if decision.get_navigation_action().get_request().get_uri() == 'about:blank':
                return False
        elif kind != WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            return False
        decision.ignore()
        return True

    def grid_request(self, data):
        app = self.get_application()
        action = data['action']
        if action == 'choose':
            chooser = Gtk.FileChooserDialog(title='选择工作目录', transient_for=self, modal=True,
                                            action=Gtk.FileChooserAction.SELECT_FOLDER)
            chooser.add_buttons('取消', Gtk.ResponseType.CANCEL, '选择', Gtk.ResponseType.ACCEPT)
            chooser.set_local_only(True)
            try:
                folder = Path(data['directory']).expanduser()
                chooser.set_current_folder(str(folder if folder.is_dir() else Path.home()))
                selected = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
            finally:
                chooser.destroy()
            return dict(action=action, directory=selected)
        if action == 'present':
            group = next((g for g in groups(app) if g.get_id() == data['id']), None)
            if not group:
                raise ValueError('这组分屏已关闭。')
            group.present()
        if action == 'launch':
            model = data['model']
            if model and (model not in self.model_keys or model.startswith(('-', '@')) or data['mode'] != 'pi'):
                raise ValueError('请选择模型库中的可用模型。')
            launch(app, self.store.root, data['layout'], data['directory'], data['mode'], model)
        return dict(action=action, groups=group_info(app))

    def cancel_discovery(self, *_):
        self.discovery_id += 1
        if self.discovery_cancel is not None:
            self.discovery_cancel.set()
            self.discovery_cancel = None

    def discover_async(self, provider):
        if not isinstance(provider, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', provider):
            raise ValueError('供应商 ID 无效。')
        self.cancel_discovery()
        self.discovery_id += 1
        request_id = self.discovery_id
        cancel_event = Event()
        self.discovery_cancel = cancel_event
        root = self.store.root
        state = self.store.load()

        def worker():
            try:
                models = Store.discover(root, provider, cancel_event)
                response = dict(action='discovered', provider=provider, models=models, state=state)
            except (ValueError, OSError) as exc:
                response = dict(error=str(exc), action='discovered', provider=provider, state=state)
            except Exception:
                response = dict(error='获取模型失败，请检查供应商配置和本机网络。', action='discovered',
                                provider=provider, state=state)

            def deliver():
                if request_id != self.discovery_id:
                    return False
                self.discovery_cancel = None
                self.view.evaluate_javascript('receive(' + javascript_json(response) + ')', -1)
                return False

            GLib.idle_add(deliver)

        Thread(target=worker, name='pi-studio-model-discovery', daemon=True).start()

    def request(self, _, result):
        try:
            data = json.loads(result.get_js_value().to_string())
            if data['action'] == 'folder':
                Gio.AppInfo.launch_default_for_uri(self.store.root.as_uri(), None)
                return
            if data['action'] == 'cancel_discovery':
                self.cancel_discovery()
                response = dict(action='cancel_discovery', state=self.store.load(),
                                groups=group_info(self.get_application()), directory=self.directory,
                                startPage=self.start_page)
                self.view.evaluate_javascript('receive(' + javascript_json(response) + ')', -1)
                return
            if data['action'] in ('launch', 'choose', 'present'):
                response = self.grid_request(data)
            else:
                store = deepcopy(self.store)
                if data['action'] == 'save':
                    store.save(data['kind'], data['data'], data['new'], data['delete'])
                    state = store.load()
                elif data['action'] == 'save_discover':
                    store.save(data['kind'], data['data'], data['new'], False)
                    state = store.load()
                    self.model_keys = {m['key'] for m in state['models']}
                    self.store = store
                    self.discover_async(data['data']['name'].strip())
                    return
                elif data['action'] == 'discover':
                    self.discover_async(data['provider'])
                    return
                elif data['action'] == 'import_models':
                    state = store.import_models(data['provider'], data['models'])
                else:
                    state = store.load()
                self.model_keys = {m['key'] for m in state['models']}
                response = dict(state=state, action=data['action'], groups=group_info(self.get_application()),
                                directory=self.directory, startPage=self.start_page)
                self.store = store
        except (ValueError, OSError, GLib.Error) as exc:
            response = dict(error=str(exc))
        except Exception as exc:
            response = dict(error=f'配置格式异常（{type(exc).__name__}），请检查源文件。')
        self.view.evaluate_javascript('receive(' + javascript_json(response) + ')', -1)


def activate(app, page=None, directory=None, root=ROOT):
    window = next((w for w in app.get_windows() if isinstance(w, Window)), None)
    if window is None:
        window = Window(app, root, page or 'home', directory)
    elif page == 'grid':
        window.start_page = page
        window.view.evaluate_javascript('window.openGrid?.()', -1)
    window.show_all()
    window.present()


def command_line(app, cmd):
    options = cmd.get_options_dict().end().unpack()
    cwd = Path(cmd.get_cwd() or Path.home())
    try:
        if len(cmd.get_arguments()) != 1:
            raise ValueError('请使用 --grid 2x2 选择布局。')
        if 'grid' in options:
            folder = cwd / Path(options.get('directory', '.')).expanduser()
            launch(app, ROOT, options['grid'], folder, 'shell' if options.get('shell') else 'pi')
        elif 'directory' in options or 'shell' in options:
            raise ValueError('--shell、--directory 需要和 --grid 一起使用。')
        else:
            activate(app, directory=cwd)
    except (ValueError, OSError, GLib.Error) as exc:
        cmd.printerr_literal(f'Pi Studio: {exc}\n')
        return 1
    return 0


if __name__ == '__main__':
    GLib.set_application_name('Pi Studio')
    GLib.set_prgname('io.pi.Studio')
    application = Gtk.Application(application_id='io.pi.Studio', flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    for name, short, arg, label, placeholder in [
        ('grid', 0, GLib.OptionArg.STRING, '直接打开一组 Pi 分屏', '2x2'),
        ('directory', ord('d'), GLib.OptionArg.STRING, '指定分屏工作目录', '目录'),
        ('shell', 0, GLib.OptionArg.NONE, '仅打开普通终端', None),
        ('debug', 0, GLib.OptionArg.NONE, '显示界面调试日志', None),
    ]:
        application.add_main_option(name, short, GLib.OptionFlags.NONE, arg, label, placeholder)
    application.connect('activate', activate)
    application.connect('command-line', command_line)
    sys.exit(application.run(sys.argv))
