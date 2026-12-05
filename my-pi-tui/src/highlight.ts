// highlight.ts 轻量语法高亮 —— 给 Markdown 代码块上色（关键字/字符串/数字/注释/函数名）。
//
// MarkdownTheme.highlightCode(code, lang) => string[]  期望返回"已着色"的每一行。
// 我们不做完整词法分析，只做足够好看的高亮：
// 支持语言：java / python / js / ts / go / rust 等（关键字并集 + 通用规则）

const KEYWORDS: Record<string, string[]> = {
  java: ["public","private","protected","class","interface","extends","implements","static","final","void","int","long","double","float","boolean","char","byte","short","new","return","if","else","for","while","do","switch","case","break","continue","try","catch","finally","throw","throws","import","package","this","super","null","true","false","abstract","synchronized","volatile","instanceof","enum"],
  python: ["def","class","return","if","elif","else","for","while","break","continue","import","from","as","try","except","finally","raise","with","lambda","yield","pass","in","not","and","or","is","None","True","False","async","await","global","nonlocal","assert","del","print"],
  js: ["function","const","let","var","return","if","else","for","while","do","switch","case","break","continue","try","catch","finally","throw","new","class","extends","import","export","default","async","await","yield","typeof","instanceof","this","super","null","undefined","true","false","of","in"],
  go: ["func","package","import","return","if","else","for","range","switch","case","break","continue","var","const","type","struct","interface","map","chan","go","defer","select","nil","true","false","make","new"],
  rust: ["fn","let","mut","const","struct","enum","impl","trait","pub","use","mod","return","if","else","for","while","loop","match","break","continue","self","Self","true","false","Some","None","Ok","Err","async","await","move"],
};
// js 和 ts 共享基础关键字（ts 额外加类型相关）
KEYWORDS.ts = [...KEYWORDS.js, "interface", "type", "enum", "implements", "readonly", "private", "public", "protected", "abstract", "declare"];

// ANSI 颜色
const C = {
  kw: (s: string) => `\x1b[38;5;81m${s}\x1b[0m`,   // 关键字：青蓝
  str: (s: string) => `\x1b[38;5;150m${s}\x1b[0m`,  // 字符串：淡绿
  num: (s: string) => `\x1b[38;5;215m${s}\x1b[0m`,  // 数字：橙
  comment: (s: string) => `\x1b[90m${s}\x1b[0m`,    // 注释：灰
  fn: (s: string) => `\x1b[38;5;222m${s}\x1b[0m`,   // 函数名：浅黄
  reset: "\x1b[0m",
};

/** 高亮一行代码，返回着色后的字符串。
 *  inBlock: 传入时表示"本行开头是否处于块注释中"（用于跨行块注释），
 *           返回 { text, inBlock } —— inBlock 为"本行结束时是否仍在块注释中"。 */
function highlightLine(line: string, kws: Set<string>, inBlock = false): { text: string; inBlock: boolean } {
  // ① 块注释续行（上一行进入了 /* 但还没结束 */）
  if (inBlock) {
    const end = line.indexOf("*/");
    if (end === -1) return { text: C.comment(line), inBlock: true };  // 整行仍是注释
    return {
      text: C.comment(line.slice(0, end + 2)) + highlightLine(line.slice(end + 2), kws, false).text,
      inBlock: false,
    };
  }

  // ② 整行注释（// 或 # 开头）
  const lineCommentMatch = line.match(/^(\s*)(\/\/|#)(.*)$/);
  if (lineCommentMatch) {
    return { text: lineCommentMatch[1] + C.comment(lineCommentMatch[2] + lineCommentMatch[3]), inBlock: false };
  }

  // 逐 token 扫描：字符串 / 数字 / 标识符 / 块注释
  let out = "";
  let i = 0;
  const n = line.length;
  while (i < n) {
    const ch = line[i];
    // 块注释 /* ... */（可能本行内结束，也可能延伸到后续行）
    if (ch === "/" && line[i + 1] === "*") {
      const end = line.indexOf("*/", i + 2);
      if (end === -1) {
        out += C.comment(line.slice(i));
        return { text: out, inBlock: true };      // 本行没结束 → 状态传给下一行
      }
      out += C.comment(line.slice(i, end + 2));
      i = end + 2;
      continue;
    }
    // 字符串（" ' `）
    if (ch === '"' || ch === "'" || ch === "`") {
      const quote = ch;
      let j = i + 1;
      while (j < n && line[j] !== quote) {
        if (line[j] === "\\") j++;   // 跳过转义
        j++;
      }
      j = Math.min(j + 1, n);
      out += C.str(line.slice(i, j));
      i = j;
      continue;
    }
    // 行内注释 // （在非字符串后）
    if (ch === "/" && line[i + 1] === "/") {
      out += C.comment(line.slice(i));
      break;
    }
    // 数字
    if (/[0-9]/.test(ch) && (i === 0 || !/[A-Za-z_]/.test(line[i - 1]))) {
      let j = i;
      while (j < n && /[0-9.xXa-fA-F_]/.test(line[j])) j++;
      out += C.num(line.slice(i, j));
      i = j;
      continue;
    }
    // 标识符（可能是关键字/函数名）
    if (/[A-Za-z_]/.test(ch)) {
      let j = i;
      while (j < n && /[A-Za-z0-9_]/.test(line[j])) j++;
      const word = line.slice(i, j);
      if (kws.has(word)) {
        out += C.kw(word);
      } else if (line[j] === "(") {
        // 后面紧跟括号 → 当函数名
        out += C.fn(word);
      } else {
        out += word;
      }
      i = j;
      continue;
    }
    // 其它字符原样
    out += ch;
    i++;
  }
  return { text: out, inBlock: false };
}

/** 对整段代码按语言高亮，返回每行着色结果 */
export function highlightCode(code: string, lang?: string): string[] {
  const key = (lang ?? "").toLowerCase();
  const kwList = KEYWORDS[key] ?? KEYWORDS.java;   // 未知语言默认按 Java 关键字
  const kws = new Set(kwList);
  let inBlock = false;                              // ⭐ 块注释跨行状态
  return code.split("\n").map((ln) => {
    const r = highlightLine(ln, kws, inBlock);
    inBlock = r.inBlock;
    return r.text;
  });
}
