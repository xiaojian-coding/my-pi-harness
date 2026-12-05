// chat-cards.ts —— 聊天区卡片式消息组件
//
// 提供：
//   userBubble(text, theme)            用户消息（带左侧竖条）
//   ToolCardComponent                  工具执行卡片（可折叠结果，Ctrl+T toggle）
//   compactionCard(before, after, theme) 上下文压缩摘要卡片


import { Text, Container } from "@earendil-works/pi-tui";
import type { Theme } from "./theme.js";

/** 用户消息气泡：左侧竖条 + 粗体，视觉上和 AI 区分开 */
export function userBubble(text: string, theme: Theme): Container {
  const box = new Container();
  // 用竖条模拟气泡：每行前缀 "┃ "
  const lines = text.split("\n");
  for (const ln of lines) {
    box.addChild(new Text(theme.accent("┃ ") + theme.bold(ln)));
  }
  return box;
}

/** 工具执行卡片（类组件）：支持 Ctrl+T 展开/收起完整结果 */
export class ToolCardComponent extends Container {
  private name: string;
  private result: string;
  private theme: Theme;
  private durationMs: number;
  private expanded = false;

  constructor(name: string, result: string, theme: Theme, durationMs = 0) {
    super();
    this.name = name;
    this.result = result;
    this.theme = theme;
    this.durationMs = durationMs;
    this.rebuild();
  }

  toggle(): void {
    this.expanded = !this.expanded;
    this.rebuild();
  }

  private rebuild(): void {
    this.clear();
    const t = this.theme;
    const oneLine = this.result.replace(/\n/g, " ").slice(0, 70);
    const dur = this.durationMs > 0 ? t.dim(` (${this.durationMs}ms)`) : "";
    this.addChild(new Text(t.yellow("┌ 🔧 ") + t.bold(this.name) + dur + t.dim(` → ${oneLine}`)));
    if (this.expanded) {
      for (const ln of this.result.split("\n").slice(0, 30)) {
        this.addChild(new Text(t.dim("│ ") + ln));
      }
    }
    this.addChild(new Text(t.dim("└") + t.dim(this.expanded ? " (Ctrl+T 收起)" : " (结果已折叠，Ctrl+T 展开)")));
  }
}

/** 压缩摘要卡片：一条紧凑提示 */
export function compactionCard(before: number, after: number, theme: Theme): Container {
  const box = new Container();
  box.addChild(new Text(
    theme.green("┌ [compaction] ") + theme.dim(`已压缩 ${before} 条 → ${after} 条`)
  ));
  box.addChild(new Text(theme.dim("└ 旧对话已折叠为摘要")));
  return box;
}
