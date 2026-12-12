"""Render only the demo WebView, never screen pixels or an existing profile."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from app import Window, Gtk, Gio, GLib, WebKit2


class Demo(Window):
    def request(self, manager, result):
        if json.loads(result.get_js_value().to_string()).get('action') == 'load':
            super().request(manager, result)


def samples(root):
    (root/'agents').mkdir()
    (root/'settings.json').write_text(json.dumps(dict(defaultProvider='demo', defaultModel='assistant')))
    models = [dict(id='assistant', name='Example Assistant'), dict(id='planner', name='Example Planner')]
    (root/'models.json').write_text(json.dumps({'providers': {'demo': {
        'baseUrl': 'https://example.invalid/v1', 'api': 'openai-completions', 'models': models}}}))
    for name in ('planner', 'worker', 'reviewer', 'scout'):
        (root/'agents'/f'{name}.md').write_text(
            f'---\nname: {name}\ndescription: Example\nmodel: demo/assistant\ntools: [read]\n---\n\nExample only.\n')


def snapshot(view, result, page):
    surface = view.get_snapshot_finish(result)
    if len(set(bytes(surface.get_data()))) < 32:
        raise ValueError('Empty WebKit snapshot')
    surface.write_to_png(str(Path(__file__).with_name(page + '.png')))
    completed.append(page)
    if page == 'overview':
        view.evaluate_javascript('openGrid()', -1)
        GLib.timeout_add(450, check, 'batch')
    else:
        Gtk.main_quit()


def ready(view, result, page):
    if not view.evaluate_javascript_finish(result).to_boolean():
        GLib.timeout_add(150, check, page)
        return
    view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, snapshot, page)


def check(page):
    condition = "!!document.querySelector('.hero')" if page == 'overview' else "!!document.querySelector('#start-grid')"
    window.view.evaluate_javascript(condition + " && document.body.textContent.includes('Example Assistant')",
                                    -1, None, None, None, ready, page)
    return False


app = Gtk.Application(application_id='io.pi.Studio.Demo', flags=Gio.ApplicationFlags.NON_UNIQUE)
app.register()
completed = []
with TemporaryDirectory(prefix='studio-demo-') as tmp:
    samples(Path(tmp))
    window = Demo(app, Path(tmp), directory='~/Example-Project')
    window.show_all()
    GLib.timeout_add(1200, check, 'overview')
    GLib.timeout_add_seconds(15, Gtk.main_quit)
    Gtk.main()
    window.destroy()
    if completed != ['overview', 'batch']:
        raise SystemExit('未能渲染两张演示图片，请检查桌面会话和 python3-gi-cairo。')
