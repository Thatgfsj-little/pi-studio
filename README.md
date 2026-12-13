# Pi Studio

Linux 桌面应用，将 Pi 配置管理和可并行启动的终端分屏整合在一个本机窗口里。不需要 Web 服务；无需安装 GNOME Shell 扩展。

![以虚构设置重新生成的 Pi Studio 示例](overview.png)

## 功能

- 通过本地窗口管理 Pi 的模型、供应商、子代理、MCP、技能和常用配置。
- 在自定义供应商配置中主动获取 API 模型列表，勾选后导入；模型上下文和最大输出支持 `128K`、`1.5M` 等单位格式。
- 启动 1×1 至 4×4 独立 Pi 会话，或打开普通终端；可选工作目录与本组模型。
- 每组独立窗口，支持单格放大、焦点切换、字体缩放、会话重启和复制粘贴。
- 通过 Pi 命令行启动，不共享会话状态；工作目录下的文件仍由每个进程按当前 OS 用户权限访问。

![使用虚构配置的批量启动界面](batch.png)

## 环境

已在 Debian 13、GNOME 48、GTK 3、WebKitGTK 4.1、VTE 2.91、Python 3.13 和 Pi 1.10 上验证。

Debian/Ubuntu 所需依赖：

```bash
sudo apt install python3 python3-gi python3-gi-cairo python3-yaml gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-vte-2.91 desktop-file-utils
```

启动 Pi 会话需另行安装 Pi CLI；Pi 需要 Node.js 22.19 或更新版本。应用不会替你配置模型服务、登录或密钥。请在图形桌面会话中使用，并确保 `pi` 和 `node` 在启动环境的 PATH 中。

## 安装

在解压后的发行包目录运行：

```bash
./install.sh
```

应用和启动器安装在当前用户目录。默认安装**不**启用或安装 `extensions/studio-agents.ts`，以免安装包默认向 Pi 进程装载可执行扩展。启用 Pi 内的 `/studio`、`/agents` 和 `subagent` 功能之前，先检查该扩展源码，再明确选择：

```bash
./install.sh --with-pi-extension
```

安装位置为 `${XDG_DATA_HOME:-~/.local/share}/pi-studio`，启动器为 `~/.local/bin/pi-studio`。安装器拒绝覆盖不属于本应用的同名目录、启动器和桌面入口。扩展安装到 `~/.pi/agent/extensions/studio-agents.ts`；若已有其他同名扩展，普通安装不碰它，选择扩展安装则会中止。升级时会更新此前由安装器启用且未被手工修改的扩展。

扩展在 Pi 进程内执行，具有当前账户权限。安装后重启 Pi 或运行 `/reload`。发行包不带预设角色，请在「子代理」页新建角色并选择工具。若只需要只读角色，请仅选 `read`、`grep`、`find`、`ls`；`bash` 也能写入文件。模型调用按所选供应商计费。

应用默认管理 `~/.pi/agent`，编辑配置前会将旧版写入 `studio-backup/`。备份和源配置均可能含密钥，勿上传或附在问题报告里。

「获取可用模型」仅支持 OpenAI 兼容、Anthropic Messages 和 Google Generative AI 协议。它读取供应商现有 API key、Pi 的非 OAuth `auth.json` API key 或本机环境变量；不会执行密钥/请求头命令，也不会把凭据传入 WebView。为保护密钥，远程明文 HTTP 地址会被拒绝（仅允许 loopback HTTP）；远程模型服务请使用 HTTPS。Pi 内置的 OAuth 或账户模型列表应直接在 Pi 的 `/model` 中管理。

卸载：

```bash
./install.sh --uninstall
```

卸载器只删除带本应用所有权标记的安装目录，并且只移除经比对与发行版一致的桌面入口、启动器及（如果有）扩展。不会删除 Pi 的个人配置、登录凭据或会话。

## 使用

从应用菜单搜索 **Pi Studio**。点击侧栏「批量启动」，选择布局、目录、普通终端或 Pi 会话，然后启动。可选模型是 Pi CLI 的临时 `--model` 参数，不会更改默认模型；如果未选，Pi 按其自身设置选择模型。

也可从终端启动：

```bash
pi-studio --grid 2x2
pi-studio --grid 1x3 -d ~/Example-Project
pi-studio --grid 3x3 --shell
```

`-d` 需要指向已有目录。省略 `-d` 会使用启动器的当前工作目录。快捷键：`Ctrl+Shift+方向键` 切换格子；`Ctrl+Shift+Enter` 放大或恢复；`F11` 全屏；`Ctrl+Shift+C/V` 复制粘贴；`Ctrl` 加 `+`、`-` 或 `0` 调整终端字体。

每个窗口是一组独立会话，共享所选项目目录。**在多个格子同时运行可修改文件的任务可能造成写入冲突**；Pi 的 shell 工具拥有当前用户可访问的权限。关闭一格可按 `Ctrl+D`；点退出提示重新启动会开启新会话，恢复旧对话请在 Pi 中使用 `/resume`。

## 测试

从解压后的源码目录执行。测试使用临时配置，GUI 测试需图形桌面或 Xvfb。分屏测试以离线模式打开本机临时配置；子代理测试还需可运行的 Pi CLI 和 Node.js，并只请求本机模拟服务：

```bash
python3 -B tests/window.py
python3 -B tests/models.py
python3 -B tests/grid.py
python3 -B tests/agents.py
```

只从人工检查过的源码创建截图：

```bash
python3 -B capture-demo.py
```

截图使用合成设置及 WebView 内容快照，不读取、截取或上传真实用户屏幕。

## 许可和隐私

项目源码按 **GNU GPL-3.0-or-later** 授权，全文见 [`COPYING`](COPYING)，归属与标识见 [`LICENSE-STATUS.md`](LICENSE-STATUS.md)。Pi 与相关名称、图标及上游软件仍归其各自权利人所有；本项目不是其官方客户端，也不代表其背书。

发行包不含个人模型配置、授权文件、日志、运行会话、凭据、Git 历史、机器用户名或真实项目路径。截图重新生成自临时虚构配置。安装程序不会上传任何数据，也不修改 Pi 的个人配置。
