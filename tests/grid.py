"""Run Pi Studio's WebKit → GTK → PTY path with local-only disposable settings."""
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Window, Gtk, Gio, GLib, activate, groups, launch
from workspace import Vte


def wait(check, seconds=12):
    end = time.monotonic() + seconds
    while not check():
        if time.monotonic() > end:
            raise AssertionError(f'Timeout: {check.__code__.co_firstlineno}')
        GLib.MainContext.default().iteration(False)
        time.sleep(.004)


def js(code):
    results = []
    window.view.evaluate_javascript(code, -1, None, None, None, lambda _, result, _data: results.append(result), None)
    wait(lambda: results)
    return window.view.evaluate_javascript_finish(results[0]).to_string()


def pane_text(pane):
    return pane.get_child_by_name('terminal').get_text_format(Vte.Format.TEXT) or ''


def check(root, project):
    global window
    window = Window(app, root, directory=project)
    window.show_all()
    wait(lambda: not window.view.is_loading())
    wait(lambda: js('!!document.querySelector("header .primary")') == 'true')
    assert js('$("header .primary").click();document.querySelectorAll("[data-size]").length') == '9'
    def cancel_dialog():
        for dialog in Gtk.Window.list_toplevels():
            if isinstance(dialog, Gtk.FileChooserDialog) and dialog.get_visible():
                dialog.response(Gtk.ResponseType.CANCEL)
                return False
        return True
    GLib.timeout_add(150, cancel_dialog)
    js('$(\'[data-act="choose"]\').click()')
    wait(lambda: js('!busy') == 'true')
    assert js('grid.directory') == str(project)
    assert js('$(\'[data-size="3x3"]\').click();$("#start-grid").textContent').strip() == '启动 9 个 Pi 会话'
    js('window.chooseValue=(k,v)=>{const e=$(`[name=${k}]`);e.value=v;e.dispatchEvent(new Event("change"));};true')
    assert js('chooseValue("rows",4);chooseValue("cols",4);$("#start-grid").textContent').strip() == '启动 16 个 Pi 会话'
    js('$(\'[data-size="2x2"]\').click();chooseValue("gridModel","local/grid-test");$("#start-grid").click()')
    wait(lambda: groups(app))
    group, = groups(app)
    assert len(group.panes) == 4 and group.argv[1:] == ['--model', 'local/grid-test']
    wait(lambda: all('grid-test' in pane_text(pane) and project.name in pane_text(pane) for pane in group.panes), 25)
    assert js('grid.groups[0].live') == '4'
    group.select(1)
    group.toggle()
    wait(lambda: group.panes[1].get_allocated_width() > group.get_allocated_width() * .8)
    group.select(3)
    group.toggle()
    wait(lambda: all(pane.get_parent().get_visible() for pane in group.panes))
    group.panes[0].get_child_by_name('terminal').feed_child(b'GRID_UNSENT')
    wait(lambda: 'GRID_UNSENT' in pane_text(group.panes[0]))
    assert all('GRID_UNSENT' not in pane_text(p) for p in group.panes[1:])
    group.panes[2].get_child_by_name('terminal').feed_child(b'\x04')
    wait(lambda: group.panes[2].get_visible_child_name() == 'retry')
    wait(lambda: js('grid.groups[0].live') == '3')
    group.panes[2].get_visible_child().clicked()
    wait(lambda: 'grid-test' in pane_text(group.panes[2]) and len(group.live) == 4)
    print('Four Pi terminals, independent input, zoom, exit and restart OK')
    js('$(\'[data-mode="shell"]\').click();$(\'[data-size="1x3"]\').click();$("#start-grid").click()')
    wait(lambda: len(groups(app)) == 2)
    shells = next(w for w in groups(app) if w is not group)
    assert len(shells.panes) == 3 and shells.kind == '终端'
    wait(lambda: js('grid.groups.length') == '2')
    window.destroy()
    assert all(len(g.live) == len(g.panes) for g in groups(app))
    activate(app, 'grid', project, root)
    window = next(w for w in app.get_windows() if isinstance(w, Window))
    wait(lambda: not window.view.is_loading())
    wait(lambda: js('document.querySelectorAll("#groups button").length') == '2')
    def cancel_close():
        for dialog in Gtk.Window.list_toplevels():
            if isinstance(dialog, Gtk.MessageDialog):
                dialog.response(Gtk.ResponseType.CANCEL)
                return False
        return True
    GLib.timeout_add(100, cancel_close)
    assert shells.confirm_close()
    assert len(shells.live) == 3
    shells.destroy()
    wait(lambda: js('grid.groups.length') == '1')
    for size, folder in [('5x1', project), ('0x1', project), ('2x2', root/'missing')]:
        try:
            launch(app, root, size, folder)
        except ValueError:
            continue
        raise AssertionError((size, folder))
    try:
        window.grid_request(dict(action='launch', model='not/available', mode='pi', layout='2x2', directory=str(project)))
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted unknown model')
    assert len(groups(app)) == 1
    group.panes[0].get_child_by_name('terminal').feed_child(b'\x15')
    wait(lambda: 'GRID_UNSENT' not in pane_text(group.panes[0]))
    for pane in group.panes:
        pane.get_child_by_name('terminal').feed_child(b'\x04')
    wait(lambda: not group.live)
    assert not group.confirm_close()
    print('Shell mode, reopening Studio, live group list, close guard and validation OK')


app = Gtk.Application(application_id='io.pi.Studio.GridTest', flags=Gio.ApplicationFlags.NON_UNIQUE)
app.register()
with TemporaryDirectory(prefix='pi-grid-') as tmp:
    root = Path(tmp)/'agent'
    project = Path(tmp)/'测试 目录'
    project.mkdir()
    root.mkdir()
    os.environ.update(PI_OFFLINE='1', PI_CODING_AGENT_DIR=str(root))
    settings = root/'settings.json'
    settings.write_text(json.dumps(dict(defaultProvider='local', defaultModel='base')))
    (root/'models.json').write_text(json.dumps({'providers': {'local': dict(api='openai-completions',
        baseUrl='http://127.0.0.1:9/v1', apiKey='offline-test-only', models=[dict(id='base'), dict(id='grid-test')])}}))
    try:
        check(root, project)
        assert json.loads(settings.read_text())['defaultModel'] == 'base'
    finally:
        for w in app.get_windows():
            w.destroy()
