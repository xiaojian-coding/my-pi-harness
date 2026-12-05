"""
my_pi.core.memory —— 长期记忆（带相关性检索）

把"用户偏好/事实"存到 memory/MEMORY.md，跨会话共享。
条目式：一条一个事实，用分隔符隔开。

   升级：相关性检索——记忆多时按当前对话检索相关条目注入，
   而不是全量塞进 system prompt（省上下文 + 聚焦注意力）。
"""

import os
import re

ENTRY_DELIMITER = "\n§\n"      # 条目分隔符
MAX_CHARS = 4000               # 记忆总字数上限（提升，因为有检索了）
MAX_ENTRIES = 200              # 记忆条目数上限（防大量超短条目刷屏）
RELEVANT_THRESHOLD = 8         # 记忆超过这么多条才启用检索

# 中文常见"虚词/停用词"——做 2-gram 时过滤含这些字的组合，减少误匹配
_STOP_CHARS = set("的了和是在我你他她有也就都而及与着过地得个这那么吗呢吧啊")


class MemoryStore:
    """长期记忆存储（带检索）。"""

    def __init__(self, mem_dir):
        self.mem_dir = mem_dir
        self.file_path = os.path.join(mem_dir, "MEMORY.md")
        self.entries = []              # 记忆条目列表
        self._load()

    def _load(self):
        os.makedirs(self.mem_dir, exist_ok=True)
        if os.path.exists(self.file_path):
            with open(self.file_path, "r", encoding="utf-8") as f:
                text = f.read().strip()
            if text:
                self.entries = [e.strip() for e in text.split(ENTRY_DELIMITER) if e.strip()]

    def _save(self):
        os.makedirs(self.mem_dir, exist_ok=True)
        # 原子写：先写临时文件再替换（防写一半崩了损坏）
        tmp = self.file_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(ENTRY_DELIMITER.join(self.entries))
        os.replace(tmp, self.file_path)

    def add(self, content):
        """加一条记忆。返回提示信息。"""
        content = content.strip()
        if not content:
            return "（内容为空，未记录）"
        # 去重：已存在完全相同的不重复加
        if content in self.entries:
            return f"（已存在相同记忆，跳过）：{content}"
        # ⭐ 条目数上限（防大量超短条目刷屏）
        if len(self.entries) >= MAX_ENTRIES:
            return f"记忆条数已满（上限 {MAX_ENTRIES} 条），请先删除一些旧记忆。"
        new_entries = self.entries + [content]
        total = len(ENTRY_DELIMITER.join(new_entries))
        if total > MAX_CHARS:
            return f"记忆已满（上限 {MAX_CHARS} 字），请先删除一些旧记忆。"
        self.entries.append(content)
        self._save()
        return f"已记住：{content}"

    def remove(self, keyword):
        """删除包含某关键词的记忆。"""
        before = len(self.entries)
        self.entries = [e for e in self.entries if keyword not in e]
        removed = before - len(self.entries)
        self._save()
        return f"删除了 {removed} 条记忆。"

    def list_all(self):
        """列出全部记忆（给 /memory 之类的查看命令用）。没有则返回提示。"""
        if not self.entries:
            return "（暂无长期记忆）"
        lines = [f"共 {len(self.entries)} 条记忆："]
        for i, e in enumerate(self.entries, 1):
            lines.append(f"{i}. {e}")
        return "\n".join(lines)

    def clear(self):
        """清空全部记忆。返回删除条数提示。"""
        n = len(self.entries)
        self.entries = []
        self._save()
        return f"已清空 {n} 条记忆。"

    # ---------- 检索 ----------
    # 传统做法：记忆全塞系统提示 → 记忆多了会撑爆上下文、分散注意力。
    # 升级做法：记忆超过 8 条时，按当前对话检索相关条目，只注入相关的。
    @staticmethod
    def _tokenize(text):
        """
        轻量分词：英文按单词
        中文没有空格，怎么分词？——用 2-gram（连续两字），这是轻量分词的经典土办法
        """
        text = text.lower()
        words = set(re.findall(r"[a-z0-9_]+", text))
        # 中文 2-gram（连续汉字两两组合），跳过含虚词的组合（减少"模式"这类误匹配）
        cjk = re.findall(r"[\u4e00-\u9fff]+", text)
        for seg in cjk:
            for i in range(len(seg) - 1):
                gram = seg[i:i + 2]
                if gram[0] in _STOP_CHARS or gram[1] in _STOP_CHARS:
                    continue                       # 含虚词（的了和…）→ 丢弃
                words.add(gram)
            if len(seg) == 1 and seg not in _STOP_CHARS:
                words.add(seg)   # "严格模式" → {"严格","格模","模式"}
        return words

    # 计分
    def search(self, query, top_k=5, min_score=0.2):
        """
        按 query 检索最相关记忆条目。返回 [(score, entry)]（分数从高到低）。
        min_score：低于此分数视为不相关（过滤巧合匹配）。
        """
        if not query or not self.entries:
            return []
        q_tokens = self._tokenize(query)   # 问题分词
        if not q_tokens:
            return []
        scored = []
        for e in self.entries:
            e_tokens = self._tokenize(e)   # 每条记忆分词
            if not e_tokens:
                continue
            hit = len(q_tokens & e_tokens)   # 交集 = 命中几个词
            if hit == 0:
                continue
            denom = max(1, min(len(q_tokens), 8))  # 命中数 / 问题词数（上限8防稀释）
            score = hit / denom
            # 只看分数阈值：只要命中得分够（停用词已在分词时过滤，命中即有意义）。
            # 不额外要求 hit>=2——否则"只命中1个强相关词（如 python）但 query 长"会被误丢。
            if score >= min_score:
                scored.append((score, e))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]

    #  检索在何时触发
    def format_for_prompt(self, query=None):
        """
        注入 system prompt 的记忆文本。
        记忆多 + 有 query → 只注入相关条目；否则全量。
        """
        if not self.entries:
            return ""

        if query and len(self.entries) > RELEVANT_THRESHOLD:  # 记忆多 + 有当前问题 → 检索
            hits = self.search(query, top_k=5)
            if hits:
                lines = ["## 你记得的相关用户信息（从长期记忆检索）："]
                for score, e in hits:
                    lines.append(f"- {e}")
                return "\n".join(lines)
            # 检索不到相关 → 不全量塞，给个提示即可
            return ""

        # 记忆少 / 无 query → 全量
        lines = ["## 你记得的用户信息（长期记忆）："]
        for e in self.entries:
            lines.append(f"- {e}")
        return "\n".join(lines)
