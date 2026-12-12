"""TermGrid panes for Pi Studio. Imported only when a group is opened."""
import os
import re
import shutil
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('Vte', '2.91')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte

HERE = Path(__file__).resolve().parent

CSS = b'''
.pi-workspace, .pi-workspace headerbar { background: #191b26; color: #ececf5; }
.pi-workspace headerbar { min-height: 36px; }
.pi-workspace headerbar button { min-height: 20px; margin: 3px; color: #ececf5; background: #303449; border: none; box-shadow: none; text-shadow: none; }
.pi-workspace headerbar button:hover { background: #514481; }
.pi-workspace .pane { background: #191b26; box-shadow: inset 0 0 0 2px #36394c; }
.pi-workspace .pane.active { box-shadow: inset 0 0 0 2px #ab99ff; }
.pi-workspace .retry { background: #303449; color: #e1dbff; border: 1px solid #544c79; border-radius: 9px; padding: 9px 16px; box-shadow: none; text-shadow: none; }
.pi-workspace .retry:hover { background: #514481; }
.pi-workspace vte-terminal { padding: 4px; }
'''


def command(mode, model, root):
    # Desktop launches don't read .bashrc and may otherwise use the system Node 20.
    env = dict(os.environ)
    for key in ('AI_AGENT', 'PI_CODING_AGENT', 'PI_SESSION_ID', 'PI_SESSION_FILE', 'PI_PROVIDER',
                'PI_MODEL', 'PI_REASONING_LEVEL', 'OSC7577_TOKEN', 'TERM', 'VTE_VERSION'):
        env.pop(key, None)
    env['COLORTERM'] = 'truecolor'
    if mode == 'shell':
        argv = [Vte.get_user_shell() or '/bin/sh']
    else:
        home = Path.home()
        nodes = []
        for node in home.glob('.local/node-v*/bin/node'):
            match = re.match(r'node-v(\d+)\.(\d+)\.(\d+)(?:-|$)', node.parents[1].name)
            if match and node.is_file() and os.access(node, os.X_OK):
                version = tuple(map(int, match.groups()))
                if version >= (22, 19, 0):
                    nodes.append((version, str(node.parent)))
        paths = [p for p in env.get('PATH', os.defpath).split(':') if os.path.isabs(p)]
        paths.extend([str(home/'.npm-global/bin'), str(home/'.local/bin')])
        if nodes:
            paths.insert(0, max(nodes)[1])
        env['PATH'] = ':'.join(dict.fromkeys(paths))
        env['PI_CODING_AGENT_DIR'] = str(root)
        pi = shutil.which('pi', path=env['PATH'])
        if not pi:
            raise ValueError('找不到 Pi，请检查 PATH 或 ~/.npm-global/bin/pi。')
        argv = [pi] + (['--model', model] if model else [])
    return argv, [f'{key}={value}' for key, value in env.items()]


class Workspace(Gtk.ApplicationWindow):
    def __init__(self, app, rows, cols, folder, mode, model, root, another, changed):
        self.argv, self.env = command(mode, model, root)
        self.rows, self.cols, self.folder = rows, cols, folder
        self.kind = 'Pi' if mode == 'pi' else '终端'
        self.title_text = f'{self.kind}  ·  {rows} × {cols}  ·  {Path(folder).name or folder}'
        self.changed = changed
        self.focused = 0
        self.single = self.full = self.closed = False
        self.scale = 0.9 if max(rows, cols) >= 3 else 1.0
        self.panes = []
        self.live = set()
        super().__init__(application=app, title=self.title_text, default_width=1100, default_height=720)
        self.set_icon_from_file(str(HERE/'studio.svg'))
        self.get_style_context().add_class('pi-workspace')
        if not hasattr(app, 'grid_style'):
            app.grid_style = Gtk.CssProvider()
            app.grid_style.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(self.get_screen(), app.grid_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.header = Gtk.HeaderBar(show_close_button=True)
        self.header.set_tooltip_text(f'{folder}\nF11 全屏  ·  Ctrl+Shift+方向键 切换  ·  Ctrl+Shift+C/V 复制/粘贴  ·  Ctrl + / − 缩放')
        self.set_titlebar(self.header)
        for icon, hint, action in [('view-grid-symbolic', '回到 Pi Studio · 另开一组', another),
                                   ('view-fullscreen-symbolic', '放大当前格 / 恢复  Ctrl+Shift+Enter', self.toggle)]:
            button = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
            button.set_tooltip_text(hint)
            button.connect('clicked', lambda _, fn=action: fn())
            self.header.pack_start(button)
        grid = Gtk.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=2, column_spacing=2)
        self.add(grid)
        font = Gio.Settings.new('org.gnome.desktop.interface').get_string('monospace-font-name')
        for i in range(rows * cols):
            frame = Gtk.EventBox(hexpand=True, vexpand=True)
            frame.get_style_context().add_class('pane')
            grid.attach(frame, i % cols, i // cols, 1, 1)
            pane = Gtk.Stack(homogeneous=False, margin=2)
            frame.add(pane)
            term = Vte.Terminal()
            term.set_scrollback_lines(10000)
            term.set_font(Pango.FontDescription.from_string(font))
            term.set_font_scale(self.scale)
            term.set_colors(Gdk.RGBA(.92, .93, .97, 1), Gdk.RGBA(22/255, 23/255, 33/255, 1), [])
            term.connect('focus-in-event', lambda _, event, n=i: self.highlight(n))
            term.connect('button-press-event', self.context_menu, i)
            term.connect('child-exited', self.exited, i)
            pane.add_named(term, 'terminal')
            retry = Gtk.Button(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            retry.get_style_context().add_class('retry')
            retry.connect('clicked', lambda _, n=i: self.spawn(n))
            pane.add_named(retry, 'retry')
            self.panes.append(pane)
        self.connect('key-press-event', self.key)
        self.connect('delete-event', self.confirm_close)
        self.connect('destroy', self.destroyed)
        self.maximize()
        self.show_all()
        for i in range(len(self.panes)):
            self.spawn(i)
        self.select(0)

    def destroyed(self, *_):
        self.closed = True
        self.changed()

    def spawn(self, i):
        pane = self.panes[i]
        term = pane.get_child_by_name('terminal')
        pane.set_visible_child(term)
        term.reset(True, True)
        if not os.path.isdir(self.folder) or not os.access(self.folder, os.X_OK):
            self.exited(term, -1, i, '工作目录不可用，请检查目录后重试。')
            return
        self.live.add(i)
        term.spawn_async(Vte.PtyFlags.DEFAULT, self.folder, self.argv, self.env,
                         GLib.SpawnFlags(Vte.SPAWN_NO_PARENT_ENVV), None, None, -1, None, self.spawned, i)
        if i == self.focused:
            term.grab_focus()

    def spawned(self, term, pid, error, i):
        if self.closed or term is None:
            return
        if error:
            self.exited(term, -1, i, str(error))
        else:
            self.changed()

    def exited(self, term, status, i, error=None):
        if self.closed:
            return
        self.live.discard(i)
        button = self.panes[i].get_child_by_name('retry')
        label = f'{self.kind} 已退出' if not status else '启动失败' if error else f'异常退出 ({os.waitstatus_to_exitcode(status)})'
        button.set_label(label + ' · 重新打开')
        if status and not error:
            error = (term.get_text_format(Vte.Format.TEXT) or '').strip()[-700:]
        button.set_tooltip_text(error or None)
        self.panes[i].set_visible_child_name('retry')
        if i == self.focused:
            self.select(i)
        self.changed()

    def highlight(self, i):
        self.panes[self.focused].get_parent().get_style_context().remove_class('active')
        self.focused = i
        self.panes[i].get_parent().get_style_context().add_class('active')
        self.header.set_title(f'Pi Studio    /    {self.title_text}    ·    {i + 1} / {len(self.panes)}')

    def select(self, i):
        for n, pane in enumerate(self.panes):
            pane.get_parent().set_visible(not self.single or n == i)
        self.highlight(i)
        self.panes[i].get_visible_child().grab_focus()

    def toggle(self):
        self.single = not self.single
        self.select(self.focused)

    def key(self, _, event):
        k = Gdk.keyval_to_lower(event.keyval)
        if k == Gdk.KEY_F11:
            self.full = not self.full
            if self.full:
                self.fullscreen()
            else:
                self.unfullscreen()
            return True
        if not event.state & Gdk.ModifierType.CONTROL_MASK:
            return False
        if k in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_minus, Gdk.KEY_0):
            delta = -.1 if k == Gdk.KEY_minus else .1
            self.scale = 1 if k == Gdk.KEY_0 else max(.5, min(2.5, self.scale + delta))
            for pane in self.panes:
                pane.get_child_by_name('terminal').set_font_scale(self.scale)
            return True
        if not event.state & Gdk.ModifierType.SHIFT_MASK:
            return False
        term = self.panes[self.focused].get_child_by_name('terminal')
        if k == Gdk.KEY_c:
            term.copy_clipboard_format(Vte.Format.TEXT)
        elif k == Gdk.KEY_v:
            term.paste_clipboard()
        elif k == Gdk.KEY_Return:
            self.toggle()
        elif k in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            r, c = divmod(self.focused, self.cols)
            r = (r + (k == Gdk.KEY_Down) - (k == Gdk.KEY_Up)) % self.rows
            c = (c + (k == Gdk.KEY_Right) - (k == Gdk.KEY_Left)) % self.cols
            self.select(r * self.cols + c)
        else:
            return False
        return True

    def context_menu(self, term, event, i):
        if event.button != 3:
            return False
        self.select(i)
        menu = Gtk.Menu()
        menu.attach_to_widget(term, None)
        for label, action in [('复制', lambda: term.copy_clipboard_format(Vte.Format.TEXT)),
                              ('粘贴', term.paste_clipboard), ('恢复网格' if self.single else '放大这一格', self.toggle)]:
            item = Gtk.MenuItem(label=label)
            item.connect('activate', lambda _, fn=action: fn())
            menu.append(item)
        menu.connect('selection-done', lambda m: m.destroy())
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def confirm_close(self, *_):
        if not self.live:
            return False
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                   text=f'关闭这一组中的 {len(self.live)} 个会话？')
        dialog.format_secondary_text('仍在运行的任务会被中断。其他分屏组不受影响。')
        dialog.add_button('取消', Gtk.ResponseType.CANCEL)
        dialog.add_button('关闭这一组', Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        return answer != Gtk.ResponseType.ACCEPT
