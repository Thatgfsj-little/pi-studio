import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import { spawn } from "node:child_process";
import { Type } from "typebox";
import {
  createAgentSession, DefaultResourceLoader, getAgentDir, ModelRuntime, parseFrontmatter,
  SessionManager, SettingsManager, truncateHead, type ExtensionAPI,
} from "@earendil-works/pi-coding-agent";

const builtins = ["read", "grep", "find", "ls", "bash", "edit", "write"];
const levels = ["off", "minimal", "low", "medium", "high", "xhigh", "max"] as const;
type Level = typeof levels[number];
type Profile = { name: string; description: string; tools: string[]; model?: string; alternatives: string[]; thinking?: Level; body: string };

// Only user profiles. Never take an unlisted model, working directory or extra permissions from tool arguments.
function profiles() {
  const dir = join(getAgentDir(), "agents"), agents = new Map<string, Profile>(), warnings: string[] = [];
  let files;
  try { files = readdirSync(dir, { withFileTypes: true }); } catch { files = []; }
  for (const file of files) {
    if (!file.isFile() || !file.name.endsWith(".md")) continue;
    try {
      const { frontmatter: f, body } = parseFrontmatter<Record<string, unknown>>(readFileSync(join(dir, file.name), "utf8"));
      if (f.enabled === false) continue;
      const { name, description, model, thinking, alternatives = [] } = f;
      const tools = typeof f.tools === "string" ? f.tools.split(",").map(t => t.trim()) :
        f.tools === undefined ? ["read", "bash", "edit", "write"] : f.tools;
      if (typeof name !== "string" || !/^[\w-]+$/.test(name) || !body.trim() || agents.has(name) ||
          typeof description !== "string" || !Array.isArray(tools) || tools.some(t => !builtins.includes(t)) ||
          !Array.isArray(alternatives) || alternatives.some(m => typeof m !== "string" || !m.includes("/")) ||
          (model !== undefined && (typeof model !== "string" || !model.includes("/"))) ||
          (thinking !== undefined && !levels.includes(thinking as Level))) throw Error();
      agents.set(name, { name, description, tools, model: model as string | undefined, alternatives, thinking: thinking as Level | undefined, body });
    } catch { warnings.push(`配置无效或重名：${file.name}`); }
  }
  const summary = [...agents.values()].map(p => [
    `${p.name} · ${p.model || "跟随主模型"} · ${p.thinking || "跟随思考等级"} · ${p.tools.join(",") || "无工具"}`,
    `  ${p.description}`, ...(p.alternatives.length ? [`  可选 model：${p.alternatives.join(", ")}`] : []),
  ].join("\n"));
  return { agents, list: [...summary, ...warnings].join("\n") || "暂无可用子代理，请在 /studio 中配置。" };
}

export default function(pi: ExtensionAPI) {
  pi.registerCommand("agents", { description: "查看可用子代理、模型与工具", handler: async (_, ctx) => {
    ctx.ui.notify(profiles().list, "info");
  }});
  pi.registerCommand("studio", { description: "打开 Pi Studio 管理窗口", handler: async (_, ctx) => {
    const child = spawn(join(homedir(), ".local/bin/pi-studio"), [], { detached: true, stdio: "ignore" });
    child.on("error", e => ctx.ui.notify(e.message, "error"));
    child.unref();
  }});
  pi.registerTool({
    name: "subagent", label: "子代理", executionMode: "sequential",
    description: "不传参数列出角色、模型与工具；传 agent 和 task 派发一个独立任务。可用角色：" + [...profiles().agents.keys()].join(", "),
    promptSnippet: "列出或调用用户配置的子代理，使用独立上下文。",
    promptGuidelines: ["使用 subagent 前先以 {} 核对能力。task 必须写清范围、限制、相关路径和交付要求。"],
    parameters: Type.Object({
      agent: Type.Optional(Type.String()), task: Type.Optional(Type.String()),
      model: Type.Optional(Type.String({ description: "省略时使用角色默认模型。仅可指定该角色列出的可选 model 完整 ID。" })),
    }, { additionalProperties: false }),
    async execute(_id, { agent, task, model: override }, signal, update, ctx) {
      const { agents, list } = profiles();
      const result = (text: string) => ({ content: [{ type: "text" as const, text }], details: { agent } });
      if (!agent && !task && !override) return result(list);
      const p = agent && agents.get(agent);
      if (!p || !task?.trim()) throw Error(`请指定有效 agent 和非空 task。\n${list}`);
      const active = pi.getActiveTools();
      const tools = p.tools.filter(t => active.includes(t) || (active.includes("read") && ["grep", "find", "ls"].includes(t)));
      const primary = p.model || (ctx.model && `${ctx.model.provider}/${ctx.model.id}`);
      if (override && override !== primary && !p.alternatives.includes(override)) throw Error(`${agent} 未授权使用 ${override}`);
      const key = override || primary;
      const modelRuntime = await ModelRuntime.create();
      const slash = key?.indexOf("/") ?? -1;
      const model = key && modelRuntime.getModel(key.slice(0, slash), key.slice(slash + 1));
      if (!model) throw Error(`找不到子代理模型：${key}，请检查 Pi 模型配置。`);
      const cwd = ctx.cwd, agentDir = getAgentDir();
      const settingsManager = SettingsManager.inMemory({}, { projectTrusted: false });
      const resourceLoader = new DefaultResourceLoader({
        cwd, agentDir, settingsManager, noExtensions: true, noSkills: true, noThemes: true, noPromptTemplates: true,
        appendSystemPromptOverride: base => [...base, `你是子代理 ${p.name}，仅完成分派任务，不得再委派或提交云端变更。向主助手报告结果、验证和限制。\n${p.body}`],
      });
      await resourceLoader.reload();
      signal?.throwIfAborted();
      const { session } = await createAgentSession({
        cwd, agentDir, settingsManager, modelRuntime, model, thinkingLevel: p.thinking ?? ctx.thinkingLevel,
        tools, resourceLoader, sessionManager: SessionManager.inMemory(cwd),
      });
      const stop = () => { void session.abort(); };
      const cancel = AbortSignal.any([...(signal ? [signal] : []), AbortSignal.timeout(900_000)]);
      cancel.addEventListener("abort", stop, { once: true });
      try {
        const title = `${p.name} · ${key} · ${session.thinkingLevel} · ${session.getActiveToolNames().join(",") || "无工具"}`;
        update?.(result(title));
        session.subscribe(e => { if (e.type === "tool_execution_start") update?.(result(`${title}\n正在使用 ${e.toolName}`)); });
        cancel.throwIfAborted();
        await session.prompt(task, { expandPromptTemplates: false });
        cancel.throwIfAborted();
        const last = session.messages.findLast(m => m.role === "assistant");
        if (last?.role !== "assistant") throw Error("子代理没有返回消息");
        if (last.stopReason !== "stop") throw Error(last.errorMessage || `子代理未正常完成：${last.stopReason}`);
        const text = session.getLastAssistantText()?.trim();
        if (!text) throw Error("子代理没有返回文本");
        const out = truncateHead(text);
        return result(`${title}\n${out.content}${out.truncated ? "\n[已截断，请缩小任务范围]" : ""}`);
      } finally {
        cancel.removeEventListener("abort", stop);
        session.dispose();
      }
    },
  });
}
