#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu

SOURCE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
DATA=${XDG_DATA_HOME:-"$HOME/.local/share"}
BIN_DIR="$HOME/.local/bin"
APP="$DATA/pi-studio"
LAUNCHER="$BIN_DIR/pi-studio"
DESKTOP="$DATA/applications/io.pi.Studio.desktop"
EXT="$HOME/.pi/agent/extensions/studio-agents.ts"
MARKER=org.pi.Studio:user-install:v1
WITH_EXTENSION=false

usage() { printf '用法：%s [--with-pi-extension | --uninstall]\n' "$0"; }
case "$#:${1-}:${2-}" in
    0::) ;;
    1:--with-pi-extension:) WITH_EXTENSION=true ;;
    1:--uninstall:) ;;
    1:-h:|1:--help:) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
owned_app() { [ -f "$APP/.pi-studio-install-marker" ] && [ "$(cat "$APP/.pi-studio-install-marker")" = "$MARKER" ]; }

if [ "${1-}" = --uninstall ]; then
    if [ -L "$APP" ]; then
        printf '拒绝跟随符号链接：%s\n' "$APP" >&2; exit 1
    fi
    if owned_app; then
        if [ -f "$LAUNCHER" ] && [ ! -L "$LAUNCHER" ] && cmp -s "$LAUNCHER" "$APP/bin/pi-studio"; then rm -- "$LAUNCHER"; fi
        if [ -f "$DESKTOP" ] && [ ! -L "$DESKTOP" ] && cmp -s "$DESKTOP" "$APP/io.pi.Studio.desktop"; then rm -- "$DESKTOP"; fi
        if [ -f "$APP/.installed-pi-extension" ] && [ -f "$EXT" ] && [ ! -L "$EXT" ] && cmp -s "$EXT" "$APP/extensions/studio-agents.ts"; then rm -- "$EXT"; fi
        for file in app.py config.py grid.js ui.js style.css workspace.py studio.svg COPYING LICENSE-STATUS.md README.md overview.png batch.png io.pi.Studio.desktop .installed-pi-extension .pi-studio-install-marker; do
            rm -f -- "$APP/$file"
        done
        for file in tests/agents.py tests/window.py tests/models.py tests/grid.py extensions/studio-agents.ts bin/pi-studio; do
            if [ ! -L "$APP/${file%/*}" ]; then rm -f -- "$APP/$file"; fi
        done
        rmdir -- "$APP/tests" "$APP/extensions" "$APP/bin" "$APP" 2>/dev/null || true
        if command -v update-desktop-database >/dev/null 2>&1 && [ -d "$DATA/applications" ]; then update-desktop-database "$DATA/applications" 2>/dev/null || true; fi
        printf 'Pi Studio 已卸载；Pi 的配置、会话和凭据均已保留。\n'
    else
        printf '未找到本安装器管理的 Pi Studio，未删除任何文件。\n'
    fi
    exit 0
fi

for file in app.py config.py grid.js ui.js style.css workspace.py studio.svg COPYING LICENSE-STATUS.md README.md overview.png batch.png extensions/studio-agents.ts io.pi.Studio.desktop.in bin/pi-studio; do
    [ -f "$SOURCE/$file" ] || { printf '发行包缺少文件：%s\n' "$file" >&2; exit 1; }
done
if { [ -e "$APP" ] || [ -L "$APP" ]; } && { [ -L "$APP" ] || ! owned_app; }; then
    printf '拒绝覆盖非 Pi Studio 目录：%s\n' "$APP" >&2; exit 1
fi
for dir in "$APP/tests" "$APP/bin" "$APP/extensions"; do
    if [ -L "$dir" ]; then printf '拒绝跟随符号链接：%s\n' "$dir" >&2; exit 1; fi
done
if { [ -e "$LAUNCHER" ] || [ -L "$LAUNCHER" ]; } && { [ -L "$LAUNCHER" ] || ! owned_app || ! cmp -s "$LAUNCHER" "$APP/bin/pi-studio"; }; then
    printf '拒绝覆盖已有启动器：%s\n' "$LAUNCHER" >&2; exit 1
fi
if { [ -e "$DESKTOP" ] || [ -L "$DESKTOP" ]; } && { [ -L "$DESKTOP" ] || ! owned_app || ! cmp -s "$DESKTOP" "$APP/io.pi.Studio.desktop"; }; then
    printf '拒绝覆盖已有桌面入口：%s\n' "$DESKTOP" >&2; exit 1
fi
if owned_app && [ -f "$APP/.installed-pi-extension" ] && [ -e "$EXT" ]; then WITH_EXTENSION=true; fi
if [ "$WITH_EXTENSION" = true ] && { [ -e "$EXT" ] || [ -L "$EXT" ]; } && { [ -L "$EXT" ] || ! owned_app || [ ! -f "$APP/.installed-pi-extension" ] || ! cmp -s "$EXT" "$APP/extensions/studio-agents.ts"; }; then
    printf '已有不同的用户级 Pi 扩展：%s；未改动该文件。请先备份并人工审核。\n' "$EXT" >&2; exit 1
fi
command -v desktop-file-validate >/dev/null 2>&1 || { echo '缺少 desktop-file-validate；请安装 desktop-file-utils。' >&2; exit 1; }
/usr/bin/python3 -c 'import gi,yaml; gi.require_version("Gtk","3.0"); gi.require_version("WebKit2","4.1"); gi.require_version("Vte","2.91")' 2>/dev/null || {
    printf '%s\n' '缺少 Python/GTK/VTE 组件；Debian/Ubuntu：' \
        'sudo apt install python3-gi python3-gi-cairo python3-yaml gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-vte-2.91 desktop-file-utils' >&2
    exit 1
}

TEMP=$(mktemp -d)
trap 'rm -f -- "$TEMP/io.pi.Studio.desktop"; rmdir -- "$TEMP"' EXIT
/usr/bin/python3 - "$SOURCE/io.pi.Studio.desktop.in" "$TEMP/io.pi.Studio.desktop" "$LAUNCHER" "$APP/studio.svg" "$MARKER" <<'PY'
from pathlib import Path
import sys
template, target, exe, icon, marker = sys.argv[1:]
if any(ch in exe + icon for ch in '\n\r\t"`$%\\'):
    sys.exit('安装路径包含桌面入口不支持的特殊字符。')
text = Path(template).read_text().replace('@EXEC@', f'"{exe}"').replace('@ICON@', icon).replace('@MARKER@', marker)
Path(target).write_text(text)
PY
desktop-file-validate "$TEMP/io.pi.Studio.desktop"
mkdir -p -- "$APP/tests" "$APP/extensions" "$APP/bin" "$BIN_DIR" "$DATA/applications"
printf '%s\n' "$MARKER" > "$APP/.pi-studio-install-marker"
for file in app.py config.py grid.js ui.js style.css workspace.py studio.svg COPYING LICENSE-STATUS.md README.md overview.png batch.png; do install -m 0644 -- "$SOURCE/$file" "$APP/$file"; done
for file in agents.py window.py models.py grid.py; do [ ! -f "$SOURCE/tests/$file" ] || install -m 0644 -- "$SOURCE/tests/$file" "$APP/tests/$file"; done
install -m 0644 -- "$SOURCE/extensions/studio-agents.ts" "$APP/extensions/studio-agents.ts"
install -m 0755 -- "$SOURCE/bin/pi-studio" "$APP/bin/pi-studio"
install -m 0755 -- "$SOURCE/bin/pi-studio" "$LAUNCHER"
install -m 0644 -- "$TEMP/io.pi.Studio.desktop" "$APP/io.pi.Studio.desktop"
install -m 0644 -- "$TEMP/io.pi.Studio.desktop" "$DESKTOP"
if [ "$WITH_EXTENSION" = true ]; then
    mkdir -p -- "$(dirname -- "$EXT")"
    install -m 0644 -- "$APP/extensions/studio-agents.ts" "$EXT"
    : > "$APP/.installed-pi-extension"
fi
if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database "$DATA/applications" 2>/dev/null || true; fi
printf '已安装 Pi Studio。启动：%s\n源代码与 GPL-3.0-or-later 许可：%s\n' "$LAUNCHER" "$APP"
if [ "$WITH_EXTENSION" = true ]; then
    printf '已安装首方 /studio 与子代理扩展；重启 Pi 或运行 /reload。\n'
else
    printf '默认未安装可执行 Pi 扩展；审核发行包后可选择 --with-pi-extension。\n'
fi
