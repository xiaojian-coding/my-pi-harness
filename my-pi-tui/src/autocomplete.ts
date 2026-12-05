// autocomplete.ts —— 自研的自动补全 Provider——/ 补全命令、@ 补全文件，不依赖外部 fd 工具。
//
// pi-tui 内置的 CombinedAutocompleteProvider 文件补全依赖外部 fd 工具，
// 我们用 fs 扫描实现同等功能：
//   - "/" 开头 → 斜杠命令联想
//   - "@" 开头 → 当前项目文件联想（递归 2 层，前缀匹配）

import fs from "node:fs";
import path from "node:path";
import type {
  AutocompleteProvider,
  AutocompleteSuggestions,
  AutocompleteItem,
} from "@earendil-works/pi-tui";

export interface CmdDef {
  name: string;
  description: string;
}

export class HarnessAutocompleteProvider implements AutocompleteProvider {
  triggerCharacters = ["@", "/"];   // 触发字符

  constructor(
    private commands: CmdDef[],
    private basePath: string,
  ) {}

  async getSuggestions(
    lines: string[],
    cursorLine: number,
    cursorCol: number,
  ): Promise<AutocompleteSuggestions | null> {
    const line = lines[cursorLine] || "";
    const before = line.slice(0, cursorCol);

    // ① 斜杠命令：行首 "/" 且还没打空格
    if (before.startsWith("/") && !before.includes(" ")) {
      const q = before.slice(1).toLowerCase();
      const items: AutocompleteItem[] = this.commands
        .filter((c) => c.name.toLowerCase().startsWith(q))
        .map((c) => ({ value: c.name, label: c.name, description: c.description }));
      if (items.length === 0) return null;
      return { items, prefix: before };
    }

    // ② @ 文件：光标前最近的 @（中间没有空格隔断）
    const at = before.lastIndexOf("@");
    if (at >= 0) {
      const query = before.slice(at + 1);
      // @ 之后到光标没有空格（说明还在同一个 @ 词里）
      if (!query.includes(" ") && !query.includes("\t")) {
        const items = this.listFiles(query);
        if (items.length === 0) return null;
        return { items, prefix: before.slice(at) };
      }
    }
    return null;
  }

  applyCompletion(
    lines: string[],
    cursorLine: number,
    cursorCol: number,
    item: AutocompleteItem,
    prefix: string,
  ): { lines: string[]; cursorLine: number; cursorCol: number } {
    const line = lines[cursorLine] || "";
    const before = line.slice(0, cursorCol - prefix.length);
    const after = line.slice(cursorCol);
    // @ 补全 → "@相对路径 "；/ 补全 → "/命令名 "
    const insert = prefix.startsWith("@")
      ? "@" + item.value + " "
      : "/" + item.value + " ";
    const newLine = before + insert + after;
    const newLines = [...lines];
    newLines[cursorLine] = newLine;
    return {
      lines: newLines,
      cursorLine,
      cursorCol: before.length + insert.length,
    };
  }

  /** 扫描项目文件（递归 2 层），边遍历边按前缀过滤 */
  private listFiles(query: string): AutocompleteItem[] {
    const results: string[] = [];
    const root = this.basePath;
    const ignore = new Set(["node_modules", "dist", ".git", "__pycache__", "sessions", "venv"]);
    const q = query.toLowerCase();

    const walk = (dir: string, rel: string, depth: number): void => {
      if (depth > 2 || results.length >= 12) return;
      let entries: fs.Dirent[];
      try {
        entries = fs.readdirSync(dir, { withFileTypes: true });
      } catch {
        return;
      }
      // 目录优先、文件其次（各自按名字排序）
      const dirs = entries.filter((e) => e.isDirectory() && !e.name.startsWith(".") && !ignore.has(e.name));
      const files = entries.filter((e) => e.isFile() && !e.name.startsWith("."));
      for (const e of [...dirs, ...files]) {
        if (results.length >= 12) return;
        const childRel = rel ? rel + "/" + e.name : e.name;
        if (childRel.toLowerCase().startsWith(q)) {
          results.push(e.isDirectory() ? childRel + "/" : childRel);
        }
        if (e.isDirectory()) walk(path.join(dir, e.name), childRel, depth + 1);
      }
    };
    walk(root, "", 0);

    return results.map((r) => ({ value: r.replace(/\/$/, ""), label: r }));
  }
}
