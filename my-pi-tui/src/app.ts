// app.ts —— TUI 主应用
// TypeScript 全屏终端 UI 的主应用，这是整个项目最大的前端文件，把 TUI 的所有功能串起来。
// 布局：Header + 聊天区 + 输入框 + Footer
// 命令：/exit /reset /tree /fork /theme /help
// 事件：流式 text_delta、tool_result 卡片、steering/followup/error

import {
  Text,
  Markdown,
  Container,
  Spacer,
  ProcessTerminal,
  TuiMainScreen,
  matchesKey,
  type EditorTheme,
} from "@earendil-works/pi-tui";
import { HarnessAutocompleteProvider } from "./autocomplete.js";
import path from "node:path";
import { KernelClient } from "./kernel-client.js";
import { CustomEditor } from "./custom-editor.js";
import { darkTheme, lightTheme, markdownTheme, type Theme, type ThemeName } from "./theme.js";
import { Selector } from "./selector.js";
import { userBubble, compactionCard, ToolCardComponent } from "./chat-cards.js";
import type { KernelEvent, TreeResult } from "./protocol.js";

// /model 选择器用到的模型信息（后端 list_models 返回，含全 provider）
interface ModelInfo {
  id: string;
  name: string;
  desc?: string;
  current?: boolean;
  provider?: string;
}

// /resume 选择器用到的会话信息（后端 list_sessions 返回）
interface SessionInfo {
  name: string;
  display_name?: string | null;
  path: string;
  message_count: number;
  preview?: string;
}

// /settings 面板用到的设置信息（后端 get_settings 返回）
interface SettingsInfo {
  provider: string;
  model: string;
  base_url: string;
  tools: string[];
  message_count: number;
  session_entries: number;
  has_memory: boolean;
  has_skills: boolean;
}

// /status 面板用到的详细状态（后端 get_status 返回）
interface StatusInfo {
  provider: string;
  model: string;
  thinking: boolean;
  effort: string;
  tools: string[];
  message_count: number;
  session_entries: number;
  approx_tokens: number;
  approx_chars: number;
  session_path?: string | null;
}

// /thinking 选择器用到的思考状态（后端 get_thinking 返回）
interface ThinkingInfo {
  thinking: boolean;
  effort: string;
}

// /compaction 压缩结果（后端 compact 返回）
interface CompactResult {
  compacted: boolean;
  before?: number;
  after?: number;
  message?: string;
}

/** 把消息 content（str 或多模态数组）提取成可显示文本，避免显示 [object Object] */
function contentToText(content: unknown): string {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    const texts = content.filter((b: any) => b?.type === "text").map((b: any) => b.text);
    return texts.join(" ") || "（图片/多模态）";
  }
  return content == null ? "" : String(content);
}

export function run(): void {
  const harnessRoot = path.resolve(import.meta.dirname, "..", "..");

  // ---- 终端与布局 ----
  const terminal = new ProcessTerminal();    // 封装真实终端（控制光标、清屏、读写按键、测尺寸）
  const tui = new TuiMainScreen(terminal);   // TUI 主屏（管理整个界面：组件树、焦点、渲染循环）

  let theme: Theme = darkTheme;  // 当前主题对象（默认深色）
  let themeName: ThemeName = "dark";

  // 把主题适配成编辑器专用格式（编辑器要 EditorTheme，不是普通 Theme）
  function editorThemeOf(t: Theme): EditorTheme {
    return {
      borderColor: t.dim,
      selectList: {
        selectedPrefix: t.accent,
        selectedText: t.bold,
        description: t.dim,
        scrollInfo: t.dim,
        noMatch: () => t.dim("无匹配项"),
      },
    };
  }

  const header = new Text("");  // 顶部命令提示（一行文字）
  const chat = new Container(); // 聊天区（容器，装所有消息）
  const footer = new Text("");  // 底部状态栏（双行）
  const editor = new CustomEditor(tui, theme, editorThemeOf(theme));  // 输入框

  // 自动补全：/ 弹命令、@ 弹文件路径
  editor.setAutocompleteProvider(
    new HarnessAutocompleteProvider(
      [
        { name: "exit", description: "退出" },
        { name: "reset", description: "清空对话" },
        { name: "tree", description: "查看会话树" },
        { name: "fork", description: "分叉回退" },
        { name: "model", description: "切换模型" },
        { name: "resume", description: "切换历史会话" },
        { name: "settings", description: "设置与状态" },
        { name: "thinking", description: "思考模式" },
        { name: "status", description: "详细状态" },
        { name: "compaction", description: "手动压缩上下文" },
        { name: "name", description: "给会话命名" },
        { name: "theme", description: "切换主题" },
        { name: "help", description: "查看全部命令" },
      ],
      harnessRoot,   // 文件补全根目录
    ),
  );

  // 欢迎语（简洁，不放大 logo）—— paddingY=0 让几行紧凑，不撑开
  chat.addChild(new Text(theme.bold("你好，有什么可以帮你的？"), 1, 0));
  chat.addChild(new Text(theme.dim("我可以读文件、写代码、跑命令，也能聊技术问题。"), 1, 0));
  chat.addChild(new Text(theme.dim("输入 / 看命令，@ 引用文件；运行中打字=插话，Esc 取消当前。"), 1, 0));
  chat.addChild(new Spacer(1));

  function renderHeader(): void {
    header.setText(
      theme.accent("my-pi-harness") +
        theme.dim("   ") + theme.cyan("/exit") + theme.dim(" ") + theme.cyan("/tree") +
        theme.dim(" ") + theme.cyan("/model") + theme.dim(" ") + theme.cyan("/resume") +
        theme.dim(" ") + theme.cyan("/help") + theme.dim("   （/help 查看全部命令）"),
    );
  }

  // ---- Footer 常驻双行状态栏——显示"模型/思考/主题"和"上下文/消息/累计/缓存"，数据从后端 get_status 拉。----
  const fs = {
    model: "deepseek-flash",
    thinking: false,
    effort: "high",
    msgCount: 0,
    approxTokens: 0,
    contextWindow: 128000,
    totalTokens: 0,
    requests: 0,
    cacheHitRate: 0,
  };//初始是默认值，syncFooterFromStatus 从后端刷新。

  //token 数格式化
  function fmtTokens(n: number): string {
    if (n < 1000) return String(n);
    if (n < 10000) return (n / 1000).toFixed(1) + "k";
    if (n < 1000000) return Math.round(n / 1000) + "k";  // 250000 → "250k"
    return (n / 1000000).toFixed(1) + "M";   // 1100000 → "1.1M"
  }

  // 设置终端窗口标题（OSC 0 转义序列；Windows Terminal/多数终端都支持）
  function updateTitle(): void {
    if (process.stdout.isTTY) {
      process.stdout.write("\x1b]2;my-pi-harness\x07");
    }
  }

  function renderFooter(): void {
    // 两行布局：配置 / 上下文 + 消息 + 提示
    const line1 =
      theme.accent(fs.model) +
      theme.dim(" · 思考 ") + (fs.thinking ? theme.yellow(fs.effort) : theme.dim("off")) +
      theme.dim(" · 主题 ") + theme.dim(themeName);
    const line2 =
      theme.dim("上下文 ") + theme.cyan(`${fmtTokens(fs.approxTokens)}/${fmtTokens(fs.contextWindow)}`) +
      theme.dim(" · ") + theme.dim(`${fs.msgCount} 条`) +
      theme.dim(" · 累计 ") + theme.yellow(`${fmtTokens(fs.totalTokens)} tok/${fs.requests} 次`) +
      (fs.cacheHitRate > 0 ? theme.dim(" · 缓存 ") + theme.green(`${fs.cacheHitRate}%`) : "") +
      theme.dim(" · 运行中可直接打字插话");
    footer.setText(line1 + "\n" + line2);
  }
 
  // 从后端拉数据
  function syncFooterFromStatus(): void {
    kernel.request("get_status").then((resp) => {
      if (resp.ok) {
        fs.model = resp.result.model;
        fs.thinking = resp.result.thinking;
        fs.effort = resp.result.effort;
        fs.msgCount = resp.result.message_count;
        fs.approxTokens = resp.result.approx_tokens ?? 0;
        fs.contextWindow = resp.result.context_window ?? 128000;
        const tu = resp.result.total_usage ?? {};
        fs.totalTokens = tu.total_tokens ?? 0;
        fs.requests = tu.requests ?? 0;
        fs.cacheHitRate = resp.result.cache_hit_rate ?? 0;
        renderFooter();
        tui.requestRender();
      }
    }).catch(() => {});
  }

  tui.addChild(header);
  tui.addChild(new Spacer(1));
  tui.addChild(chat);
  tui.addChild(new Spacer(1));
  tui.addChild(editor);
  tui.addChild(footer);
  tui.setFocus(editor);

  renderHeader();
  renderFooter();
  updateTitle();

  // ---- 流式渲染状态 ----
  let assistantComp: Markdown | null = null;    // 当前 AI 消息的 Markdown 组件
  let currentText = "";  // 累积的文字（所有 text_delta 拼起来）
  let busy = false;   // 是否正在跑（运行中）

  function newAssistantComp(): void {
    // AI 消息左侧色条前缀（和用户气泡区分）
    chat.addChild(new Text(theme.green("┃ ") + theme.accent("my-pi")));
    // 用 Markdown 组件渲染 AI 消息（流式 setText，自动渲染粗体/代码块/列表）
    assistantComp = new Markdown("", 0, 0, markdownTheme(theme));
    chat.addChild(assistantComp);
    //一条 AI 回复 = "┃ my-pi" 头部 + Markdown 正文：
  }

  // Markdown 流式节流：50ms 内多次 delta 只重渲染一次
  let mdTimer: NodeJS.Timeout | null = null;
  function flushMarkdown(): void {
    if (mdTimer) {
      clearTimeout(mdTimer);
      mdTimer = null;
    }
    if (assistantComp) {
      assistantComp.setText(currentText);
      tui.requestRender();
    }
  }
  function scheduleMarkdownFlush(): void {
    if (mdTimer) return;
    mdTimer = setTimeout(() => {
      mdTimer = null;
      if (assistantComp) {
        assistantComp.setText(currentText);
        tui.requestRender();
      }
    }, 50);
    if (typeof mdTimer.unref === "function") mdTimer.unref();
  }

  function addLine(s: string): void {
    chat.addChild(new Text(s));
  }

  // 一个思考块 = 独立对象（自己记展开状态，互不干扰）
  interface ReasoningBlock { comp: Text; text: string; expanded: boolean; }
  let reasoningBlocks: ReasoningBlock[] = [];
  let currentReasoning: ReasoningBlock | null = null;
  // 最后一个工具卡片（Ctrl+T 也能切换它的展开）
  let lastToolCard: ToolCardComponent | null = null;

  // 渲染思考块：折叠=一行摘要；展开=全文
  function drawReasoning(b: ReasoningBlock, streaming: boolean): void {
    if (!b.expanded) {
      const label = streaming ? "思考中…" : "思考过程";
      b.comp.setText(theme.dim(`💭 ${label}（${b.text.length} 字符，Ctrl+T 展开）`));
    } else {
      const head = theme.dim(`💭 思考过程（Ctrl+T 收起）`);
      const body = b.text.split("\n").map((ln) => theme.dim("│ " + ln)).join("\n");
      b.comp.setText(head + "\n" + body);
    }
  }

  // ---- 内核事件处理——TUI 和 Python 内核通信的"心脏" ----
  const kernel = new KernelClient({
    cwd: harnessRoot,  // 内核工作目录（项目根）
    onEvent: (ev: KernelEvent) => {
      switch (ev.event) {
        case "reasoning_delta":
          // 思考链：每轮 ReAct 循环可能产生一段新思考
          if (!currentReasoning) {   // 没有当前思考块 → 新建
            const comp = new Text("");  
            chat.addChild(comp);
            currentReasoning = { comp, text: "", expanded: false };
            reasoningBlocks.push(currentReasoning);
          }
          currentReasoning.text += ev.text ?? "";
          drawReasoning(currentReasoning, true);  // 显示"思考中…"
          break;
        case "retry":
          // 模型调用失败重试中：边框显示重试状态（不是卡死）
          editor.setStatus("retry", ev.text ?? "重试中");
          addLine(theme.yellow(`   ⏳ 重试：${ev.text ?? ""} — ${ev.error ?? ""}`));
          break;
        case "text_delta":
          // 正文开始：当前思考块冻结（保留它自己的状态供 Ctrl+T 展开/收起）
          if (currentReasoning) {
            drawReasoning(currentReasoning, false);
            currentReasoning = null;
          }
          editor.setStatus("working");       // 重试结束恢复 Working 状态
          if (!assistantComp) newAssistantComp();
          currentText += ev.text ?? "";
          scheduleMarkdownFlush();
          break;
        case "tool_start":
          // 工具开始执行：显示"运行中"（边框 + 一行提示），执行完 tool_result 再出卡片
          editor.setStatus("working", ev.text);
          addLine(theme.yellow(`   ⚙ ${ev.text ?? "工具"} 运行中…`));
          break;
        case "tool_result":
          flushMarkdown();               // 先把当前 AI 段落定稿
          {
            const t = ev.text ?? "";
            const idx = t.indexOf(":");
            const toolName = idx > 0 ? t.slice(0, idx) : "工具";
            const toolResult = idx > 0 ? t.slice(idx + 1).trim() : t;
            const card = new ToolCardComponent(toolName, toolResult, theme, ev.duration_ms ?? 0);
            chat.addChild(card);
            lastToolCard = card;
          }
          assistantComp = null;
          currentText = "";
          break;
        case "steering":
          addLine(theme.dim(`   💬 [插话] ${ev.text ?? ""}`));
          break;
        case "followup":
          addLine(theme.dim(`   📥 [追加任务] ${ev.text ?? ""}`));
          break;
        case "error":
          addLine(theme.red(`   ❌ ${ev.error ?? ""}`));
          break;
        case "turn_end":
        case "run_end":
          flushMarkdown();               // 定稿最后一段
          if (currentReasoning) {
            drawReasoning(currentReasoning, false);
          }
          currentReasoning = null;
          assistantComp = null;
          currentText = "";
          break;
      }
      if (ev.event === "run_end") { busy = false; editor.setStatus("idle"); syncFooterFromStatus(); }
      tui.requestRender();
    },
    onExit: (code) => {
      addLine(theme.dim(`（内核已退出，code=${code}）`));
      tui.requestRender();
    },
  });

  // ---- 选择器：/tree ----
  function openTree(): void {
    // 先请求 tree 数据，再弹出选择器
    kernel.request("tree").then((resp) => {
      if (!resp.ok) {  // RPC 失败
        addLine(theme.red(`❌ ${resp.error}`));   
        tui.requestRender();
        return;
      }
      const data = resp.result as TreeResult;  // 拿到树数据
      const items = data.entries.map((e) => {
        const inPath = data.path_ids.includes(e.id);
        const isLeaf = e.id === data.leaf_id;
        // 当前分支用绿色✓，其他分支用暗色·（视觉区分）
        const mark = inPath ? theme.green("✓") : theme.dim("·");
        const leafMark = isLeaf ? theme.yellow(" ◀当前") : "";
        return { value: e.id, label: `${mark} ${e.id} [${e.role}] ${e.preview}${leafMark}` };
      });
      const sel = new Selector(tui, theme, items, (id) => {
        addLine(theme.accent(`🌳 选中条目 ${id}（可用 /fork ${id} 回退到此处）`));
        tui.requestRender();
      }, () => {});
      sel.open();
    });
  }

  // ---- 选择器：/fork ----
  function openFork(): void {
    kernel.request("tree").then((resp) => {  // 复用 tree 数据
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const data = resp.result as TreeResult;
      // 只让用户从"用户消息"里选分叉点（更符合语义）
      const items = data.entries
        .filter((e) => e.role === "user")   // 只保留 user 消息
        .map((e) => ({ value: e.id, label: `${e.id}  ${e.preview}` }));
      if (items.length === 0) {     // 没有 user 消息
        addLine(theme.dim("（没有可作为分叉点的用户消息）"));
        tui.requestRender();
        return;
      }
      const sel = new Selector(tui, theme, items, (id) => {
        kernel.request("fork", { entry_id: id }).then((r) => {
          if (!r.ok) {
            addLine(theme.red(`❌ ${r.error}`));
          } else {
            addLine(theme.dim(`↩️ 已回退到 ${id}，当前对话：`));
            for (const m of r.result.messages) {
              const text = contentToText(m.content);
              if (m.role === "user") addLine(theme.accent("┃ ") + theme.bold(text));
              else if (m.role === "assistant") addLine(theme.green("┃ ") + text);
            }
          }
          tui.requestRender();
        });
      }, () => {});
      sel.open();
    });
  }

  // ---- 选择器：/model ——列出可用模型，选中就切换----
  function openModel(): void {
    kernel.request("list_models").then((resp) => {
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const models = resp.result.models as ModelInfo[];
      // 跨 provider 选择：value = "provider:model"，label 带家前缀（去 id 防截断）
      const items = models.map((m) => ({
        value: `${m.provider}:${m.id}`,
        label: `${m.current ? "◀当前 " : ""}[${m.provider}] ${m.name}`,
        description: m.desc,
      }));
      const sel = new Selector(tui, theme, items, (id) => {
        kernel.request("set_model", { model_id: id }).then((r) => {
          if (!r.ok) {
            addLine(theme.red(`❌ ${r.error}`));
          } else {
            // 用后端返回的最终模型名（跨家切换时 fs.model/footer 要跟着变）
            addLine(theme.accent(`已切换模型：[${r.result.provider}] ${r.result.model}`));
            fs.model = r.result.model;
            renderFooter();
          }
          tui.requestRender();
        });
      }, () => {}, 12, { minPrimaryColumnWidth: 8, maxPrimaryColumnWidth: 40 });
      sel.open();
    });
  }

  // ---- 选择器：/resume 命令——列出历史会话文件，选一个加载（切换会话） ----
  function openResume(): void {
    kernel.request("list_sessions").then((resp) => {
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const sessions = resp.result.sessions as SessionInfo[];
      if (sessions.length === 0) {
        addLine(theme.dim("（没有历史会话）"));
        tui.requestRender();
        return;
      }
      const items = sessions.map((s) => ({
        value: s.path,
        label: `${s.display_name || s.name}（${s.message_count} 条）`,
        description: s.preview,
      }));
      const sel = new Selector(tui, theme, items, (p) => {
        kernel.request("load_session", { path: p }).then((r) => {
          if (!r.ok) {
            addLine(theme.red(`❌ ${r.error}`));
          } else {
            addLine(theme.accent(`📂 已加载会话：${p}`));
            for (const m of r.result.messages || []) {
              const text = contentToText(m.content);
              if (m.role === "user") addLine(theme.accent("┃ ") + theme.bold(text));
              else if (m.role === "assistant") addLine(theme.green("┃ ") + text);
            }
          }
          tui.requestRender();
        });
      }, () => {});
      sel.open();
    });
  }

  // ---- 选择器：/settings（状态面板 + 快捷操作）----
  function openSettings(): void {
    kernel.request("get_settings").then((resp) => {
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const s = resp.result as SettingsInfo;
      // 先打印一份状态面板
      addLine(theme.accent("⚙ 设置与状态"));
      addLine(theme.dim(`  Provider : ${s.provider}`));
      addLine(theme.dim(`  模型     : ${s.model}`));
      addLine(theme.dim(`  接口     : ${s.base_url}`));
      addLine(theme.dim(`  工具(${s.tools.length}) : ${s.tools.slice(0, 8).join(", ")}${s.tools.length > 8 ? ` …等 ${s.tools.length} 个` : ""}`));
      addLine(theme.dim(`  消息数   : ${s.message_count}   会话条目: ${s.session_entries}`));
      addLine(theme.dim(`  Memory   : ${s.has_memory ? "开" : "关"}   Skills: ${s.has_skills ? "开" : "关"}`));
      tui.requestRender();

      // 再弹一个"快捷操作"选择器，选一项跳到对应功能
      const items = [
        { value: "model", label: "切换模型", description: "打开 /model 选择器" },
        { value: "resume", label: "切换会话", description: "打开 /resume 选择器" },
        { value: "theme", label: "切换主题", description: "深色 / 浅色" },
        { value: "close", label: "关闭", description: "" },
      ];
      const sel = new Selector(tui, theme, items, (v) => {
        if (v === "model") openModel();
        else if (v === "resume") openResume();
        else if (v === "theme") openTheme();
      }, () => {});
      sel.open();
    });
  }

  // ---- 选择器：/thinking 选择思考模式（关闭 / low / high / max）----
  function openThinking(): void {
    kernel.request("get_thinking").then((resp) => {
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const cur = resp.result as ThinkingInfo;
      const on = cur.thinking;
      const items = [
        { value: "off", label: `${!on ? "◀当前 " : ""}关闭思考`, description: "普通模式，更快" },
        { value: "low", label: `${on && cur.effort === "low" ? "◀当前 " : ""}开启 · low`, description: "低强度思考" },
        { value: "high", label: `${on && cur.effort === "high" ? "◀当前 " : ""}开启 · high`, description: "高强度思考（默认）" },
        { value: "max", label: `${on && cur.effort === "max" ? "◀当前 " : ""}开启 · max`, description: "最大强度思考" },
      ];
      const sel = new Selector(tui, theme, items, (v) => {
        const params = v === "off"
          ? { thinking: false }
          : { thinking: true, effort: v };
        kernel.request("set_thinking", params).then((r) => {
          if (!r.ok) addLine(theme.red(`❌ ${r.error}`));
          else {
            addLine(theme.accent(v === "off" ? "已关闭思考模式" : `思考模式：开启 · ${v}`));
            fs.thinking = v !== "off";
            if (v !== "off") fs.effort = v;
            renderFooter();
          }
          tui.requestRender();
        });
      }, () => {});
      sel.open();
    });
  }

  // ---- /status（详细状态，纯展示）----
  function showStatus(): void {
    kernel.request("get_status").then((resp) => {
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
        tui.requestRender();
        return;
      }
      const s = resp.result as StatusInfo;
      addLine(theme.accent("📊 当前状态"));
      addLine(theme.dim(`  Provider   : ${s.provider}`));
      addLine(theme.dim(`  模型       : ${s.model}`));
      addLine(theme.dim(`  思考模式   : ${s.thinking ? "开 · " + s.effort : "关"}`));
      addLine(theme.dim(`  工具(${s.tools.length}) : ${s.tools.slice(0, 8).join(", ")}${s.tools.length > 8 ? ` …等 ${s.tools.length} 个` : ""}`));
      addLine(theme.dim(`  消息数     : ${s.message_count}  会话条目: ${s.session_entries}`));
      addLine(theme.dim(`  估算 token : ${s.approx_tokens}（约 ${s.approx_chars} 字符）`));
      addLine(theme.dim(`  会话文件   : ${s.session_path ?? "（未绑定）"}`));
      tui.requestRender();
    });
  }

  // ---- /compaction（手动压缩）----
  function doCompact(): void {
    addLine(theme.dim("⏳ 正在压缩对话..."));   // 先显示"压缩中"（可能等模型生成摘要）
    tui.requestRender();
    kernel.request("compact").then((resp) => {  // 调后端 compact
      const cr = resp.result as CompactResult;
      if (!resp.ok) {
        addLine(theme.red(`❌ ${resp.error}`));
      } else if (cr.compacted) {
        chat.addChild(compactionCard(cr.before ?? 0, cr.after ?? 0, theme));
      } else {
        addLine(theme.dim(`（${cr.message ?? "未压缩"}）`));  // 没压成（消息太少）
      }
      tui.requestRender();
    });
  }

  // ---- 选择器：/theme ----
  function openTheme(): void {
    const items = [
      { value: "dark", label: "深色（dark）" },
      { value: "light", label: "浅色（light）" },
    ];
    const sel = new Selector(tui, theme, items, (v) => {
      themeName = v as ThemeName;
      theme = v === "light" ? lightTheme : darkTheme;
      // 重设编辑器主题 + 重绘头部/底部
      editor.setTheme(theme);
      renderHeader();
      renderFooter();
      addLine(theme.dim(`（已切换主题：${themeName}）`));
      tui.requestRender();
    }, () => {});
    sel.open();
  }

  // ---- 输入提交 ----
  editor.onSubmit = async (text: string) => {
    const input = text.trim();
    if (!input) return;

    if (input === "/exit") {
      tui.stop();
      await kernel.shutdown();
      process.exit(0);
    }
    if (input === "/reset") {
      await kernel.request("reset");
      addLine(theme.dim("（对话已清空）"));
      tui.requestRender();
      return;
    }
    if (input === "/tree") { openTree(); return; }
    if (input === "/fork") { openFork(); return; }
    if (input === "/model") { openModel(); return; }
    if (input === "/resume") { openResume(); return; }
    if (input === "/settings") { openSettings(); return; }
    if (input === "/thinking") { openThinking(); return; }
    if (input === "/status") { showStatus(); return; }
    if (input === "/compaction") { doCompact(); return; }
    // /name <名字>：给会话命名
    if (input === "/name" || input.startsWith("/name ")) {
      const nm = input.slice(5).trim();
      if (!nm) {
        addLine(theme.dim("用法：/name <会话名>，例如 /name 登录模块调试"));
        tui.requestRender();
        return;
      }
      kernel.request("set_name", { name: nm }).then((r) => {
        if (!r.ok) addLine(theme.red(`❌ ${r.error}`));
        else addLine(theme.accent(`📝 会话已命名：${nm}`));
        tui.requestRender();
      });
      return;
    }
    if (input === "/theme") { openTheme(); return; }
    if (input === "/help") {
      // 格式化帮助面板（分组展示全部命令）
      addLine(theme.accent("📖 全部命令"));
      addLine(theme.dim("  对话/基础"));
      addLine(theme.dim("    /exit 退出   /reset 清空对话   /name <名> 给会话命名"));
      addLine(theme.dim("  会话管理"));
      addLine(theme.dim("    /tree 会话树   /fork 分叉回退   /resume 切换会话   /compaction 手动压缩"));
      addLine(theme.dim("  模型与设置"));
      addLine(theme.dim("    /model 切换模型   /thinking 思考模式   /settings 设置与状态   /theme 切换主题"));
      addLine(theme.dim("  查看"));
      addLine(theme.dim("    /status 详细状态   /help 本帮助"));
      addLine(theme.dim("  快捷键"));
      addLine(theme.dim("    Ctrl+T 展开/收起思考与工具结果   Esc 取消当前运行   Ctrl+C 退出   输入时 ↑↓ 翻历史"));
      addLine(theme.dim("  小技巧：输入 / 弹命令补全，@ 弹文件补全；运行中打字=插话"));
      tui.requestRender();
      return;
    }

    // 运行中 → 插话
    if (busy) {
      addLine(theme.dim("💬 [插话] ") + input);
      await kernel.request("steer", { content: input });
      tui.requestRender();
      return;
    }

    editor.addToHistory(input);          // 加入输入历史（上箭头可翻回）
    chat.addChild(userBubble(input, theme));
    assistantComp = null;
    currentText = "";
    busy = true;
    editor.setStatus("working");
    kernel.request("prompt", { text: input });
  };

  // 全局快捷键：Ctrl+C 退出；Ctrl+T 展开/收起最后一个思考块
  tui.addInputListener((data: string): any => {
    if (matchesKey(data, "ctrl+c")) {
      // 先优雅关闭内核（让它写完盘），再退出
      tui.stop();
      kernel.shutdown().finally(() => process.exit(0));
      return { consume: true };
    }
    if (matchesKey(data, "ctrl+t")) {
      // 切换"最后一个思考块"或"最后一个工具卡片"的展开/收起
      const last = reasoningBlocks[reasoningBlocks.length - 1];
      if (last) {
        last.expanded = !last.expanded;
        drawReasoning(last, false);
      } else if (lastToolCard) {
        lastToolCard.toggle();
      }
      tui.requestRender();
      return { consume: true };   // 吃掉按键，别传给 Editor
    }
    if (matchesKey(data, "escape") && busy) {
      // Esc：取消当前正在运行的对话（内核在安全点退出，历史保持完整）
      kernel.request("cancel");
      addLine(theme.yellow("🛑 已请求取消（安全点退出中）"));
      tui.requestRender();
      return { consume: true };
    }
    return undefined;
  });

  // 启动
  (async () => {
    await kernel.start();
    syncFooterFromStatus();       // 启动后拉一次真实状态填 footer
    tui.start();
    tui.requestRender();
  })().catch((err) => {
    console.error("TUI 启动失败:", err);
    process.exit(1);
  });
}
