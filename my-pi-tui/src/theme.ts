// theme.ts —— 主题（深浅色配色 + ANSI 工具）
// 简易实现：用 ANSI 转义。后续可扩展成 dark/light 切换。

import { highlightCode } from "./highlight.js";

export type ThemeName = "dark" | "light";

export interface Theme {
  /** 文本颜色函数 */
  cyan: (s: string) => string;
  green: (s: string) => string;
  yellow: (s: string) => string;
  red: (s: string) => string;
  dim: (s: string) => string;
  bold: (s: string) => string;
  /** 强调色（标题、当前选中） */
  accent: (s: string) => string;
}

export const darkTheme: Theme = {
  cyan: (s) => `\x1b[38;5;81m${s}\x1b[0m`,      // 青蓝（次要高亮：命令/链接/工具名）
  green: (s) => `\x1b[38;5;114m${s}\x1b[0m`,    // 绿（成功）
  yellow: (s) => `\x1b[38;5;221m${s}\x1b[0m`,   // 暖黄（运行中/重试）
  red: (s) => `\x1b[38;5;203m${s}\x1b[0m`,
  dim: (s) => `\x1b[90m${s}\x1b[0m`,
  bold: (s) => `\x1b[1m${s}\x1b[0m`,
  accent: (s) => `\x1b[38;5;176m\x1b[1m${s}\x1b[0m`,  // 强调色：柔和紫
};

export const lightTheme: Theme = {
  cyan: (s) => `\x1b[38;5;25m${s}\x1b[0m`,      // 深青蓝（浅底）
  green: (s) => `\x1b[38;5;34m${s}\x1b[0m`,
  yellow: (s) => `\x1b[38;5;130m${s}\x1b[0m`,
  red: (s) => `\x1b[31m${s}\x1b[0m`,
  dim: (s) => `\x1b[90m${s}\x1b[0m`,
  bold: (s) => `\x1b[1m${s}\x1b[0m`,
  accent: (s) => `\x1b[38;5;90m\x1b[1m${s}\x1b[0m`,  // 深紫（浅底）
};

// MarkdownTheme：把我们的 Theme 映射成 pi-tui Markdown 组件要的 14 个颜色函数
export function markdownTheme(t: Theme) {
  return {
    heading: (s: string) => t.bold(t.accent(s)),
    link: (s: string) => t.cyan(s),
    linkUrl: (s: string) => t.dim(s),
    code: (s: string) => `\x1b[7m${s}\x1b[0m`,              // 反显（行内代码）
    codeBlock: (s: string) => `\x1b[38;5;150m${s}\x1b[0m`, // 淡绿（代码块正文）
    codeBlockBorder: (s: string) => t.dim(s),
    quote: (s: string) => t.dim(s),
    quoteBorder: (s: string) => t.dim(s),
    hr: (s: string) => t.dim(s),
    listBullet: (s: string) => t.cyan(s),
    bold: (s: string) => `\x1b[1m${s}\x1b[0m`,
    italic: (s: string) => `\x1b[3m${s}\x1b[0m`,
    strikethrough: (s: string) => `\x1b[9m${s}\x1b[0m`,
    underline: (s: string) => `\x1b[4m${s}\x1b[0m`,
    // 语法高亮：代码块每行按语言着色
    highlightCode: (code: string, lang?: string) => highlightCode(code, lang),
    codeBlockIndent: "  ",
  };
}
