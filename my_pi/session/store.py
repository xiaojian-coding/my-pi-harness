"""
my_pi.session.store —— JSONL 存储驱动

把会话条目"一行一条"读写到 .jsonl 文件。
一个文件 = 一个会话。每行一个条目。
"""

import json
import os


class JsonlStore:
    """JSONL 存储：一行一个条目。"""

    def __init__(self, path):
        self.path = path
        # 确保目录存在（不然写文件会崩）
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def append(self, entry):
        """追加一条条目到文件末尾。"""
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_all(self):
        """读出文件里所有条目（返回 list）。"""
        if not os.path.exists(self.path):
            return []
        entries = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue      # 坏行跳过，不影响其它
        return entries

    def peek(self, limit=50):
        """只读文件前 limit 条条目（用于快速预览，避免把大文件全读进内存）。"""
        if not os.path.exists(self.path):
            return []
        entries = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                if len(entries) >= limit:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return entries

    def rewrite(self, entries):
        """
        整体重写文件（用于压缩后重写历史）。
        原子写：先写临时文件再 os.replace 替换，防重写中途崩溃把会话文件写坏/截断。
        """
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for entry in entries:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)       # 原子替换
